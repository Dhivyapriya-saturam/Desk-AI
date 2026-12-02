"""Challenge 7 break-it: tool sharing, glue-code size, integration count.

    python breakit_07.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def code_lines(path):
    """Lines that are not blank, not comments, and not inside a docstring."""
    count, in_doc = 0, False
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        quotes = s.count('"""') + s.count("'''")
        if in_doc:
            in_doc = quotes % 2 == 0
            continue
        if s.startswith(('"""', "'''")):
            in_doc = quotes == 1
            continue
        if s and not s.startswith("#"):
            count += 1
    return count


# --------------------------------------------------------------------------
print("=" * 60)
print("1. Sharing the order tools with a teammate's IDE assistant")
print("=" * 60)
c6 = (HERE / "challenge_06.py").read_text(encoding="utf-8")
print("Tools are plain Python functions inside challenge_06.py:")
for name in ["get_order", "search_catalog", "check_stock", "calculate", "search_policies"]:
    line = next(i for i, l in enumerate(c6.splitlines(), 1) if l.startswith(f"def {name}("))
    print(f"  challenge_06.py:{line:<4} def {name}()")
print("\nWhat a teammate would need to copy to reuse them:")
for dep in re.findall(r"^(ORDERS_DB|CATALOG|LOG_FILE) = (.+)$", c6, re.M):
    print(f"  {dep[0]:<9} {dep[1]}")
print("  search_policies -> imports challenge_05 (Qdrant index in .desk_db5, embedding + rerank models)")
print("  the tool schemas (TOOLS list) and the call/validate/execute loop, rewritten for their assistant")
print("-> No standard interface: their assistant can't call these without custom code.")

# --------------------------------------------------------------------------
print("\n" + "=" * 60)
print("2. Third-party capability: shipping-carrier API, lines of custom glue")
print("=" * 60)
files = {"carrier_glue.py": "adapter: our tool <-> carrier API",
         "fake_carrier_api.py": "stand-in for the carrier's API"}
for name, role in files.items():
    path = HERE / name
    total = len(path.read_text(encoding="utf-8").splitlines())
    print(f"  {name:<20} {total:>3} lines total, {code_lines(path):>3} code lines   ({role})")

c7_lines = [(i, l.strip()) for i, l in enumerate((HERE / "challenge_07.py").read_text(encoding="utf-8").splitlines(), 1)
            if "carrier_glue" in l or "track_shipment" in l]
print(f"\nWiring inside challenge_07.py ({len(c7_lines)} lines):")
for i, l in c7_lines:
    print(f"  challenge_07.py:{i:<4} {l[:80]}")

glue = code_lines(HERE / "carrier_glue.py")
print(f"\n-> Custom glue for ONE system in ONE agent: {glue} code lines "
      f"(+ {len(c7_lines)} wiring lines)")

print("\nWhat the glue has to handle:")
for i, l in enumerate((HERE / "carrier_glue.py").read_text(encoding="utf-8").splitlines(), 1):
    if re.search(r"def |sleep|retry|except|raise|STATUS|status_map|\{\"", l):
        print(f"  carrier_glue.py:{i:<4} {l.strip()[:80]}")

# --------------------------------------------------------------------------
print("\n" + "=" * 60)
print("3. 5 agents x 10 systems")
print("=" * 60)
agents, systems = 5, 10
print(f"  point-to-point (custom glue each): {agents} x {systems} = {agents * systems} integrations")
print(f"  shared protocol (e.g. MCP)        : {agents} + {systems} = {agents + systems} pieces "
      f"({systems} servers + {agents} clients)")
print(f"  at ~{glue} glue lines each        : {agents * systems * glue:,} lines vs "
      f"{systems * glue:,} lines (one server per system)")
