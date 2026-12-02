"""Challenge 6: Tool calling (function calling).

The model gets a list of functions described with JSON schemas. It asks for calls,
our code validates the arguments, runs them, sends the results back, and the model
writes the final answer.

    python challenge_06.py ask "Where is order MS-10422?"
    python challenge_06.py ask --bad-descriptions "..."   stretch: one vague tool description
    python challenge_06.py chat
    python challenge_06.py selection [--bad-descriptions]  stretch: tool-selection accuracy

Tools: get_order, search_catalog, check_stock, calculate, search_policies.
Every call is logged to Desk/output/tool_calls.jsonl.

DELIBERATE LIMIT: exactly ONE round of tool calls per question (the round may contain
several calls, which all run). If the model asks for a second round, we log what it
wanted, do NOT run it, and force a final answer. Multi-step work needs an agent loop.
"""
import argparse
import ast
import csv
import json
import math
import operator
import re
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ORDERS_DB = ROOT / "seed" / "orders.db"
CATALOG = ROOT / "seed" / "catalog.csv"
LOG_FILE = HERE / "output" / "tool_calls.jsonl"

SKU_RE = re.compile(r"^MS-[A-Z]{3}[0-9]{4}$")
ORDER_RE = re.compile(r"^MS-[0-9]{5}$")
CATEGORIES = ["Valves", "Fittings", "Pumps", "Sensors", "Fasteners", "Hoses", "Gaskets", "Filters"]


# ==========================================================================
# Argument models: the model's arguments are validated before anything runs
# ==========================================================================

def normalize_sku(value: str) -> str:
    """'ms-vlv-0200' / 'MS VLV0200' -> 'MS-VLV0200'."""
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    match = re.fullmatch(r"MS([A-Z]{3})([0-9]{4})", compact)
    return f"MS-{match.group(1)}{match.group(2)}" if match else value.strip().upper()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetOrderArgs(Strict):
    order_id: str

    @field_validator("order_id")
    @classmethod
    def check(cls, v):
        v = re.sub(r"\s+", "", v).upper()
        if re.fullmatch(r"MS[0-9]{5}", v):
            v = f"MS-{v[2:]}"
        if not ORDER_RE.match(v):
            raise ValueError("order_id must look like MS-10422 (MS- followed by 5 digits)")
        return v


class CatalogFilters(Strict):
    category: Literal[tuple(CATEGORIES)] | None = None
    max_price: float | None = Field(default=None, ge=0)
    in_stock_only: bool | None = None
    hazmat: bool | None = None


class SearchCatalogArgs(Strict):
    query: str = Field(max_length=200)
    filters: CatalogFilters | None = None
    limit: int | None = Field(default=None, ge=1, le=25)


class CheckStockArgs(Strict):
    sku: str

    @field_validator("sku")
    @classmethod
    def check(cls, v):
        v = normalize_sku(v)
        if not SKU_RE.match(v):
            raise ValueError("sku must look like MS-VLV0200 (MS-, 3 letters, 4 digits)")
        return v


class CalculateArgs(Strict):
    expression: str = Field(min_length=1, max_length=300)


class SearchPoliciesArgs(Strict):
    query: str = Field(min_length=2, max_length=300)


# ==========================================================================
# Data access
# ==========================================================================

def db():
    connection = sqlite3.connect(f"file:{ORDERS_DB}?mode=ro", uri=True)  # read-only
    connection.row_factory = sqlite3.Row
    return connection


_catalog = None


def catalog() -> dict:
    global _catalog
    if _catalog is None:
        with open(CATALOG, encoding="utf-8") as f:
            _catalog = {}
            for row in csv.DictReader(f):
                specs = json.loads(row["specs"] or "{}")
                _catalog[row["sku"]] = {
                    "sku": row["sku"], "name": row["name"], "category": row["category"],
                    "unit_price": float(row["unit_price"]), "stock": int(row["stock"]),
                    "specs": specs,
                }
    return _catalog


class ToolError(Exception):
    """A failure the model should hear about (becomes a structured error result)."""
    def __init__(self, kind, message, **details):
        super().__init__(message)
        self.kind, self.details = kind, details


# ==========================================================================
# Tool implementations
# ==========================================================================

def get_order(args: GetOrderArgs):
    with db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (args.order_id,)).fetchone()
        if order is None:
            raise ToolError("not_found", f"No order with id {args.order_id} exists.",
                            order_id=args.order_id)
        items = conn.execute(
            "SELECT sku, qty, unit_price, line_total FROM order_items WHERE order_id = ? ORDER BY id",
            (args.order_id,)).fetchall()
    order = dict(order)
    today = date.today()
    order["days_since_order"] = (today - date.fromisoformat(order["order_date"])).days
    order["as_of"] = today.isoformat()
    order["items"] = [
        {**dict(i), "name": catalog().get(i["sku"], {}).get("name", "unknown SKU")} for i in items
    ]
    return order


def search_catalog(args: SearchCatalogArgs):
    from challenge_05 import tokenize       # same tokenizer as the RAG BM25 (handles SKUs, sizes)
    query_terms = set(tokenize(args.query))
    f = args.filters or CatalogFilters()
    results = []
    for p in catalog().values():
        if f.category and p["category"] != f.category:
            continue
        if f.max_price is not None and p["unit_price"] > f.max_price:
            continue
        if f.in_stock_only and p["stock"] <= 0:
            continue
        if f.hazmat is not None and ("hazmat" in p["specs"]) != f.hazmat:
            continue
        haystack = set(tokenize(f"{p['sku']} {p['name']} {p['category']} {p['specs'].get('material', '')}"))
        # also match singular/plural ("hoses" -> "hose")
        haystack |= {t.rstrip("s") for t in haystack}
        score = sum(1 for t in query_terms if t in haystack or t.rstrip("s") in haystack)
        if score or not query_terms:
            results.append((score, p))
    results.sort(key=lambda x: (-x[0], x[1]["sku"]))
    limit = args.limit or 10
    return {
        "query": args.query,
        "filters": f.model_dump(exclude_none=True),
        "total_matches": len(results),
        "results": [p for _, p in results[:limit]],
        "note": None if results else "No products matched. Try fewer or different words.",
    }


def check_stock(args: CheckStockArgs):
    product = catalog().get(args.sku)
    if product is None:
        raise ToolError("not_found", f"SKU {args.sku} is not in the catalog.", sku=args.sku)
    return {"sku": product["sku"], "name": product["name"], "stock": product["stock"],
            "in_stock": product["stock"] > 0, "unit_price": product["unit_price"]}


# ---- safe calculator: walks the AST, only numbers and whitelisted operators ----

BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
          ast.Pow: operator.pow}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
FUNCTIONS = {"round": round, "abs": abs, "min": min, "max": max, "sqrt": math.sqrt}


def safe_eval(node):
    if isinstance(node, ast.Expression):
        return safe_eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        left, right = safe_eval(node.left), safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise ToolError("invalid_expression", "Exponent or base too large.")
        return BINARY[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        return UNARY[type(node.op)](safe_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in FUNCTIONS and not node.keywords:
        return FUNCTIONS[node.func.id](*[safe_eval(a) for a in node.args])
    if isinstance(node, ast.Tuple):
        raise ToolError("invalid_expression",
                        "Commas are not allowed in numbers. Write 1875, not 1,875.")
    raise ToolError("invalid_expression",
                    f"Unsupported element '{type(node).__name__}'. Use numbers, + - * / // % ** "
                    f"( ) and {', '.join(FUNCTIONS)}().")


def calculate(args: CalculateArgs):
    expression = args.expression.replace("×", "*").replace("÷", "/")
    if re.search(r"\d\s*%", expression):
        raise ToolError("invalid_expression",
                        "Write percentages as decimals: 12% of x is 0.12 * x.")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ToolError("invalid_expression", f"Not a valid arithmetic expression: {e.msg}")
    try:
        value = safe_eval(tree)
    except ZeroDivisionError:
        raise ToolError("math_error", "Division by zero.")
    if isinstance(value, float):
        value = round(value, 10)
    return {"expression": expression, "result": value}


def search_policies(args: SearchPoliciesArgs):
    import challenge_05 as rag                       # the Challenge 5 hybrid + rerank retriever
    _, chunks = rag.retrieve(args.query, None, rag.DEFAULT)
    policy_chunks = [c for c in chunks if c["source"] != "catalog.csv"]
    return {
        "query": args.query,
        "chunks": [{
            "citation": f"[{c['label']}]",
            "document": c.get("title"), "section": c.get("section"),
            "effective_date": c.get("date"),
            "superseded_by": c.get("superseded_by"),
            "text": c["text"],
        } for c in policy_chunks],
        "note": None if policy_chunks else "No policy text matched this query.",
    }


# ==========================================================================
# Tool descriptions: written for the model like docs for a new teammate
# ==========================================================================

def nullable(schema):
    return {**schema, "type": [schema["type"], "null"]}


TOOLS = [
    {
        "type": "function", "name": "get_order", "strict": True,
        "description": (
            "Look up ONE order in the live order database by its order number. Returns status "
            "(processing | backordered | shipped | delivered | cancelled | returned), customer, "
            "order/ship/delivery dates, carrier, total, line items (sku, qty, unit_price charged, "
            "name), days_since_order and as_of (today's date). Use this for ANY question about a "
            "specific order: where it is, whether it shipped, what was on it, what was charged. "
            "Never answer order questions from memory. It cannot search by customer name or list "
            "orders; you need the exact order number. If the order does not exist you get an "
            "error of type 'not_found': tell the user and ask them to double-check the number."),
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["order_id"],
            "properties": {"order_id": {
                "type": "string",
                "description": "Order number exactly as the customer wrote it, e.g. 'MS-10422'."}},
        },
    },
    {
        "type": "function", "name": "search_catalog", "strict": True,
        "description": (
            "Find products in the catalog by words: product type, material, size, category "
            "(e.g. 'brass ball valve 1-1/2', '1 inch chemical hose'). Returns matching products "
            "with sku, name, category, unit_price (USD list price), stock and specs (hazmat, "
            "contains_lithium_battery, voltage, pressure_psi). Use this when the customer "
            "describes a product without a SKU, wants options, or wants to filter by price, "
            "category, stock or hazmat. If you already have the exact SKU and only need "
            "availability, use check_stock instead. Results are ranked by word overlap, so "
            "check the names: the top hit is not guaranteed to be what the customer meant."),
        "parameters": {
            "type": "object", "additionalProperties": False,
            "required": ["query", "filters", "limit"],
            "properties": {
                "query": {"type": "string",
                          "description": "Words describing the product. Empty string lists everything matching the filters."},
                "filters": {
                    "type": ["object", "null"], "additionalProperties": False,
                    "description": "Optional filters; null for none.",
                    "required": ["category", "max_price", "in_stock_only", "hazmat"],
                    "properties": {
                        "category": {"type": ["string", "null"], "enum": [*CATEGORIES, None]},
                        "max_price": nullable({"type": "number",
                                               "description": "Maximum unit price in USD."}),
                        "in_stock_only": nullable({"type": "boolean"}),
                        "hazmat": nullable({"type": "boolean",
                                            "description": "true = only hazmat-rated, false = exclude them."}),
                    },
                },
                "limit": nullable({"type": "integer", "description": "Max results, 1-25 (default 10)."}),
            },
        },
    },
    {
        "type": "function", "name": "check_stock", "strict": True,
        "description": (
            "Get the current stock level for ONE exact SKU. Returns sku, name, stock (units on "
            "hand), in_stock (true/false) and unit_price. Use this when you know the SKU, e.g. to "
            "answer 'is MS-VLV0200 available?' or to check whether items on a backordered order "
            "are back in stock. SKUs look like MS-VLV0200; small formatting differences such as "
            "an extra hyphen are fixed automatically. An unknown SKU returns 'not_found'. "
            "Don't use this to find products by description; use search_catalog."),
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["sku"],
            "properties": {"sku": {"type": "string", "description": "Exact SKU, e.g. 'MS-VLV0200'."}},
        },
    },
    {
        "type": "function", "name": "calculate", "strict": True,
        "description": (
            "Evaluate an arithmetic expression exactly. You MUST use this for every calculation "
            "(totals, discounts, tax, unit conversions, differences between prices or dates given "
            "as numbers). Never do maths in your head. Supports + - * / // % ** ( ) and round(), "
            "abs(), min(), max(), sqrt(). Write plain numbers without thousands separators or "
            "currency symbols, and percentages as decimals. Example: a 12% discount on 340 units "
            "at 1875 each is '340 * 1875 * (1 - 0.12)'. You may call it several times in one turn "
            "for separate figures (e.g. subtotal and discount)."),
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["expression"],
            "properties": {"expression": {"type": "string",
                                          "description": "e.g. '340 * 1875 * 0.12'"}},
        },
    },
    {
        "type": "function", "name": "search_policies", "strict": True,
        "description": (
            "Search Mainspring Supply's policy documents (returns, restocking fees, warranty, "
            "shipping, expedited and hazmat shipping, bulk discounts, credit terms, backorders, "
            "pricing corrections, damaged freight, order changes/cancellations). Returns the most "
            "relevant chunks, each with a citation label, document, section, effective_date, and "
            "superseded_by when a newer document on the same topic exists. Use this for any "
            "question about rules, fees, time limits or what the company will do. Quote the "
            "citation label after every policy claim, e.g. [07-bulk-pricing.md#1]. If two "
            "documents disagree, follow the newer effective date and say so. Ask a specific "
            "question, e.g. 'restocking fee for returned pumps' rather than 'returns'."),
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["query"],
            "properties": {"query": {"type": "string",
                                     "description": "A specific natural-language question."}},
        },
    },
]

# Stretch: the same tool, described badly on purpose.
BAD_DESCRIPTIONS = {
    # Attempt 1 was "Checks a thing." with param "id": no degradation (12/12), because the
    # name check_stock is self-explanatory. Attempt 2, below, is vague AND overlaps with
    # search_catalog, which is the realistic failure: a lazy "product lookup" description.
    "check_stock": {
        "description": "Product lookup.",
        "param": "product",
    },
}

REGISTRY = {
    "get_order": (GetOrderArgs, get_order),
    "search_catalog": (SearchCatalogArgs, search_catalog),
    "check_stock": (CheckStockArgs, check_stock),
    "calculate": (CalculateArgs, calculate),
    "search_policies": (SearchPoliciesArgs, search_policies),
}


def tool_specs(bad=False):
    if not bad:
        return TOOLS
    specs = json.loads(json.dumps(TOOLS))
    for spec in specs:
        if spec["name"] in BAD_DESCRIPTIONS:
            spec["description"] = BAD_DESCRIPTIONS[spec["name"]]["description"]
            for prop in spec["parameters"]["properties"].values():
                prop["description"] = BAD_DESCRIPTIONS[spec["name"]]["param"]
    return specs


# ==========================================================================
# Executing one tool call: validate -> run -> structured result, never a crash
# ==========================================================================

def log_call(record):
    LOG_FILE.parent.mkdir(exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def execute(name: str, raw_arguments: str, verbose=True) -> dict:
    start = time.perf_counter()
    record = {"ts": datetime.now().isoformat(timespec="seconds"), "tool": name,
              "arguments": raw_arguments}
    try:
        if name not in REGISTRY:
            raise ToolError("unknown_tool", f"There is no tool named '{name}'.",
                            available=list(REGISTRY))
        model_cls, fn = REGISTRY[name]
        try:
            args = model_cls.model_validate_json(raw_arguments or "{}")
        except ValidationError as e:
            raise ToolError("invalid_arguments", "Arguments failed validation.",
                            problems=[f"{'.'.join(map(str, err['loc'])) or 'arguments'}: {err['msg']}"
                                      for err in e.errors()])
        result = {"ok": True, "data": fn(args)}
    except ToolError as e:
        result = {"ok": False, "error": {"type": e.kind, "message": str(e), **e.details}}
    except Exception as e:  # a bug in our tool must not crash the conversation
        result = {"ok": False, "error": {"type": "internal_error",
                                         "message": f"{type(e).__name__}: {e}"}}
    record.update(ok=result["ok"], ms=round((time.perf_counter() - start) * 1000),
                  error=None if result["ok"] else result["error"])
    log_call(record)
    if verbose:
        status = "ok" if result["ok"] else f"ERROR {result['error']['type']}: {result['error']['message']}"
        print(f"  -> {name}({raw_arguments})  [{status}, {record['ms']} ms]")
    return result


# ==========================================================================
# The round trip
# ==========================================================================

INSTRUCTIONS = """You are Desk, the assistant for Mainspring Supply, an industrial parts distributor.
Today is {today}.
- Use the tools for facts: orders (get_order), products (search_catalog / check_stock),
  policies (search_policies). Never invent order details, stock, prices or policy terms.
- Every number you compute must come from the calculate tool. Do not do arithmetic yourself.
- When you need several independent lookups, request them all at once in the same turn.
- Cite policy text with its citation label, e.g. [07-bulk-pricing.md#1].
- If a tool returns an error, explain it plainly and say what the user can do next.
- You are read-only: you cannot cancel, change or place orders. Say so when asked.
- Be concise."""


def gpt():
    import challenge_05 as rag
    return rag.gpt()


def run(question, history=None, bad=False, verbose=True):
    client, model = gpt()
    tools = tool_specs(bad)
    instructions = INSTRUCTIONS.format(today=date.today().isoformat())
    items = [*(history or []), {"role": "user", "content": question}]

    # 1) model decides which tools to call (possibly several in parallel)
    first = client.responses.create(model=model, instructions=instructions, input=items,
                                    tools=tools, parallel_tool_calls=True)
    calls = [o for o in first.output if o.type == "function_call"]
    if not calls:
        if verbose:
            print("  (no tool calls)")
        return first.output_text.strip(), []

    if verbose:
        print(f"  round 1: model requested {len(calls)} tool call(s)")
    # 2) run every requested call and append its result, matched by call_id
    items += [o.model_dump(exclude_none=True) for o in first.output]
    for call in calls:
        result = execute(call.name, call.arguments, verbose)
        items.append({"type": "function_call_output", "call_id": call.call_id,
                      "output": json.dumps(result, ensure_ascii=False, default=str)})

    # 3) model writes the final answer from the tool results
    second = client.responses.create(model=model, instructions=instructions, input=items,
                                     tools=tools, parallel_tool_calls=True)
    more = [o for o in second.output if o.type == "function_call"]
    if more:
        # Single-round limit: show what it wanted, then force an answer without tools.
        if verbose:
            print(f"  round 2 REQUESTED but not run (one round only): "
                  + ", ".join(f"{c.name}({c.arguments})" for c in more))
        log_call({"ts": datetime.now().isoformat(timespec="seconds"), "tool": "(round 2 refused)",
                  "arguments": [f"{c.name}({c.arguments})" for c in more]})
        second = client.responses.create(model=model, instructions=instructions, input=items,
                                         tools=tools, tool_choice="none")
    return second.output_text.strip(), [c.name for c in calls]


# ==========================================================================
# CLI
# ==========================================================================

def ask(args):
    answer, _ = run(" ".join(args.question), bad=args.bad_descriptions)
    print("\nDesk:", answer)


def chat(args):
    print("Desk (tool calling). Commands: /reset, /exit\n")
    history = []
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in ("/exit", "exit"):
            break
        if question.lower() == "/reset":
            history = []
            continue
        answer, _ = run(question, history, bad=args.bad_descriptions)
        print("\nDesk:", answer, "\n")
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


SELECTION_CASES = [
    ("Where is order MS-10422?", "get_order"),
    ("Has MS-10055 shipped yet?", "get_order"),
    ("Is MS-VLV0200 in stock?", "check_stock"),
    ("How many units of MS-PMP0693 do you have right now?", "check_stock"),
    ("Can I get 20 of MS-FIT1076 today, do you have them?", "check_stock"),
    ("Is MS-HOS0897 available?", "check_stock"),
    ("Do you sell 1 inch chemical hoses?", "search_catalog"),
    ("Find me a brass valve under $150", "search_catalog"),
    ("What is 15% off $2,340?", "calculate"),
    ("What is 340 times 1875, minus 12%?", "calculate"),
    ("What is your hazmat surcharge?", "search_policies"),
    ("How long is the warranty on pumps?", "search_policies"),
]


def selection(args):
    """Stretch: does the model pick the right tool? Only the first model call runs (no tools)."""
    client, model = gpt()
    tools = tool_specs(args.bad_descriptions)
    instructions = INSTRUCTIONS.format(today=date.today().isoformat())
    hits = 0
    print(f"Tool selection with {'BAD' if args.bad_descriptions else 'good'} descriptions\n")
    for question, expected in SELECTION_CASES:
        r = client.responses.create(model=model, instructions=instructions, tools=tools,
                                    input=[{"role": "user", "content": question}],
                                    parallel_tool_calls=True)
        chosen = [o.name for o in r.output if o.type == "function_call"]
        ok = expected in chosen
        hits += ok
        print(f"  {'OK  ' if ok else 'MISS'} expected {expected:<15} chose {chosen or ['(none)']}  {question}")
    print(f"\nCorrect tool chosen: {hits}/{len(SELECTION_CASES)}")


def main():
    parser = argparse.ArgumentParser(description="Challenge 6: tool calling")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("ask", ask), ("chat", chat), ("selection", selection)):
        p = sub.add_parser(name)
        if name == "ask":
            p.add_argument("question", nargs="+")
        p.add_argument("--bad-descriptions", action="store_true",
                       help="stretch: replace check_stock's description with a vague one")
        p.set_defaults(func=func)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
