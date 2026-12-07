"""Challenge 9: context engineering and memory. The Challenge 8 MCP agent, with the context treated as a budget.

    python challenge_09.py run "task"                    run the agent (default config: five servers, 50+ tools)
    python challenge_09.py run --run-id X "task"         reuse run X's notes.md (resume after a restart)
    python challenge_09.py compare                       same 30-step task: Challenge 8 loop vs this loop
    python challenge_09.py tools [query]                 what the model would see up front / what search_tools returns
    python challenge_09.py memory list|search|add ...    inspect or edit the per-customer long-term memory

What changed compared with challenge_08.py (which it imports for the MCP hub, limits and stats):

  1. Budget meter      every step prints input tokens split into system prompt / tool definitions /
                       history / tool results (estimated with tiktoken, scaled to the model-reported total).
  2. Result hygiene    a tool result over MAX_INLINE_CHARS is written to a file. The model gets a summary,
                       a short preview and a handle (r003); read_result(handle, offset, limit, contains) pages it.
  3. Compaction        past COMPACT_AT tokens of history, old steps are summarised by the model (goal, rules,
                       decisions, open items, IDs). The original task stays verbatim and the last KEEP_STEPS
                       steps stay raw. Tool results older than STALE_STEPS are cleared to a stub + handle.
  4. Tools on demand   the model starts with 7 small local tools. The 50+ MCP definitions are found with
                       search_tools(query) (BM25) and only the matches are sent from the next step on.
  5. Scratchpad        notes.md per run: notes_read / notes_write. Re-read automatically after compaction.
  6. Long-term memory  per-customer SQLite store with memory_search / memory_write / memory_update. Relevant
                       facts are injected at the start of a run only if the task mentions that customer.
"""
import argparse
import asyncio
import json
import math
import os
import re
import sqlite3
import time
from collections import Counter
from contextlib import AsyncExitStack
from datetime import date, datetime
from pathlib import Path

import challenge_08 as c8

HERE = c8.HERE
OUT = HERE / "output"
CTX_DIR = OUT / "context"                    # one folder per run: notes.md, results/, trace
MEMORY_DB = OUT / "memory" / "customers.db"
FIVE = str(HERE / "mcp_servers_five.json")
TRACE_DIR = c8.TRACE_DIR

MAX_INLINE_CHARS = 3000        # tool results larger than this are written to a file
PAGE_LINES = 40                # default page size of read_result
PAGE_MAX_CHARS = 5000          # hard cap on one page
COMPACT_AT = 6000              # estimated tokens of history+results that trigger compaction
KEEP_STEPS = 4                 # newest steps kept raw by compaction
STALE_STEPS = 6                # tool results older than this many steps are cleared
NOTES_MAX_CHARS = 4000
MEMORY_TOP_K = 5


# ==========================================================================
# helpers: token estimate, BM25
# ==========================================================================

try:
    import tiktoken
    _ENC = tiktoken.get_encoding("o200k_base")
except Exception:                                    # offline / missing vocab: rough fallback
    _ENC = None


def tok(text) -> int:
    text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, default=str)
    return len(_ENC.encode(text, disallowed_special=())) if _ENC else max(1, len(text) // 4)


def words(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", str(text).lower()):
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") else w)      # crude plural strip
    return out


def bm25(query, docs, k1=1.5, b=0.75):
    """BM25 scores of `query` against each document (a string). Tiny, dependency free."""
    toks = [words(d) for d in docs]
    n = len(toks)
    if not n:
        return []
    avg = sum(map(len, toks)) / n or 1
    df = Counter(w for t in toks for w in set(t))
    scores = []
    for t in toks:
        tf, s = Counter(t), 0.0
        for q in set(words(query)):
            if q in tf:
                idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
                s += idf * tf[q] * (k1 + 1) / (tf[q] + k1 * (1 - b + b * len(t) / avg))
        scores.append(s)
    return scores


def describe(x, depth=0):
    """One-line structural description of a JSON value (what is in it, not the content)."""
    if isinstance(x, dict):
        inner = ", ".join(f"{k}: {describe(v, depth + 1) if depth < 2 else type(v).__name__}"
                          for k, v in list(x.items())[:12])
        return "{" + inner + (", ..." if len(x) > 12 else "") + "}"
    if isinstance(x, list):
        return f"list[{len(x)}]" + (f" of {describe(x[0], depth + 1)}" if x and depth < 2 else "")
    if isinstance(x, str):
        return f"str({len(x)})"
    return type(x).__name__


# ==========================================================================
# 2. tool-result hygiene: big payloads live in files, the model holds handles
# ==========================================================================

class Handles:
    def __init__(self, folder: Path):
        self.dir = folder
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index = {}                                  # handle -> {tool, chars, path}
        for p in sorted(self.dir.glob("r*.txt")):        # resume: pick up what is already there
            self.index[p.stem] = {"tool": "?", "chars": p.stat().st_size, "path": p}

    def put(self, tool, data) -> str:
        text = data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False, default=str)
        handle = f"r{len(self.index) + 1:03d}"
        path = self.dir / f"{handle}.txt"
        path.write_text(text, encoding="utf-8")
        self.index[handle] = {"tool": tool, "chars": len(text), "path": path}
        return handle

    def read(self, handle, offset=0, limit=PAGE_LINES, contains=None):
        meta = self.index.get(handle)
        if meta is None:
            return {"ok": False, "error": f"unknown handle '{handle}'. Known: {', '.join(self.index) or 'none'}"}
        lines = meta["path"].read_text(encoding="utf-8").splitlines()
        offset, limit = max(0, int(offset or 0)), max(1, min(int(limit or PAGE_LINES), 200))
        if contains:
            hits = [(i, l) for i, l in enumerate(lines) if contains.lower() in l.lower()]
            picked, size = [], 0
            for i, l in hits[offset:offset + limit]:
                if size + len(l) > PAGE_MAX_CHARS:
                    break
                picked.append(f"{i}: {l}")
                size += len(l)
            return {"ok": True, "data": {"handle": handle, "matches": len(hits), "offset": offset,
                                         "returned": len(picked), "lines": picked,
                                         "next_offset": offset + len(picked) if offset + len(picked) < len(hits) else None}}
        picked, size = [], 0
        for l in lines[offset:offset + limit]:
            if size + len(l) > PAGE_MAX_CHARS and picked:
                break
            picked.append(l)
            size += len(l)
        end = offset + len(picked)
        return {"ok": True, "data": {"handle": handle, "total_lines": len(lines), "offset": offset,
                                     "returned": len(picked), "text": "\n".join(picked),
                                     "next_offset": end if end < len(lines) else None}}

    def stub_for_big(self, tool, result, payload):
        """Replace an oversized result by summary + preview + handle (the full data stays on disk)."""
        data = result.get("data", result)
        handle = self.put(tool, data)
        full = self.index[handle]
        total_lines = len(full["path"].read_text(encoding="utf-8").splitlines())
        return {"ok": result.get("ok", True), "truncated": True, "handle": handle,
                "total_chars": len(payload), "total_lines": total_lines,
                "summary": describe(data),
                "preview": short_json(data, 500),
                "next": f"read_result(handle='{handle}', offset=0, limit={PAGE_LINES}); "
                        f"add contains='text' to search inside it"}, handle


def short_json(data, n):
    text = json.dumps(data, ensure_ascii=False, default=str)
    return text if len(text) <= n else text[:n] + "..."


# ==========================================================================
# 6. long-term memory: per-customer facts in SQLite, retrieved when relevant
# ==========================================================================

def norm_customer(name):
    return re.sub(r"\s+", " ", str(name).strip().lower())


def customer_in(name, text):
    """True when the customer name (or enough of its words) appears in the text."""
    n, t = norm_customer(name), norm_customer(text)
    if n and n in t:
        return True
    nw = [w for w in re.findall(r"[a-z0-9]+", n) if len(w) > 2]
    tw = set(re.findall(r"[a-z0-9]+", t))
    return len(nw) >= 2 and sum(w in tw for w in nw) >= min(2, len(nw))


class Memory:
    def __init__(self, path=MEMORY_DB):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer TEXT NOT NULL, fact TEXT NOT NULL,
            tags TEXT DEFAULT '', created TEXT, updated TEXT, previous TEXT DEFAULT '')""")
        self.db.commit()

    def rows(self, customer=None):
        q = "SELECT id, customer, fact, tags, updated FROM memories"
        rows = self.db.execute(q).fetchall()
        keys = ("id", "customer", "fact", "tags", "updated")
        out = [dict(zip(keys, r)) for r in rows]
        return [r for r in out if customer is None or customer_in(r["customer"], customer)
                or customer_in(customer, r["customer"])]

    def write(self, customer, fact, tags=""):
        for r in self.rows(customer):
            if norm_customer(r["customer"]) == norm_customer(customer) and r["fact"].strip().lower() == fact.strip().lower():
                return {"ok": True, "data": {"id": r["id"], "note": "identical fact already stored"}}
        now = datetime.now().isoformat(timespec="seconds")
        cur = self.db.execute("INSERT INTO memories (customer, fact, tags, created, updated) VALUES (?,?,?,?,?)",
                              (customer.strip(), fact.strip(), tags or "", now, now))
        self.db.commit()
        return {"ok": True, "data": {"id": cur.lastrowid, "stored": True}}

    def update(self, memory_id, fact):
        row = self.db.execute("SELECT fact FROM memories WHERE id=?", (memory_id,)).fetchone()
        if not row:
            return {"ok": False, "error": f"no memory with id {memory_id}"}
        now = datetime.now().isoformat(timespec="seconds")
        self.db.execute("UPDATE memories SET fact=?, updated=?, previous=? WHERE id=?",
                        (fact.strip(), now, row[0], memory_id))
        self.db.commit()
        return {"ok": True, "data": {"id": memory_id, "updated": True, "previous": row[0]}}

    def search(self, customer=None, query=None, limit=MEMORY_TOP_K):
        rows = self.rows(customer)
        if query and rows:
            scores = bm25(query, [f"{r['customer']} {r['fact']} {r['tags']}" for r in rows])
            ranked = sorted(zip(scores, rows), key=lambda p: -p[0])
            rows = [r for s, r in ranked if s > 0] or [r for _, r in ranked]
        else:
            rows.sort(key=lambda r: r["updated"], reverse=True)
        return rows[:max(1, min(int(limit or MEMORY_TOP_K), 10))]

    def relevant_to(self, task):
        """Facts worth putting in the prompt for this task: the task names the customer or an ID that
        a stored fact mentions. Nothing else is loaded. Returns (facts, total_stored)."""
        everything = self.rows()
        ids = set(re.findall(r"\bMS-\d+\b", task))
        cand = [r for r in everything if customer_in(r["customer"], task)
                or (ids and ids & set(re.findall(r"\bMS-\d+\b", r["fact"])))]
        if cand:
            scores = bm25(task, [f"{r['customer']} {r['fact']} {r['tags']}" for r in cand])
            cand = [r for _, r in sorted(zip(scores, cand), key=lambda p: -p[0])]
        return cand[:MEMORY_TOP_K], len(everything)


# ==========================================================================
# Local tools (the only definitions the model has up front) + the tool search
# ==========================================================================

def local_spec(name, description, properties, required=()):
    return {"type": "function", "name": name, "strict": False, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(required)}}


S = lambda d: {"type": "string", "description": d}
I = lambda d: {"type": "integer", "description": d}

LOCAL_SPECS = [
    local_spec("search_tools",
               "Find tools by what you want to do. Returns names + descriptions and loads them, so you can call them from the next step. You start without any business tools.",
               {"query": S("what you need, e.g. 'order status', 'draft email', 'policy search'")}, ["query"]),
    local_spec("read_result",
               "Read a stored tool result by handle (rNNN), one page at a time.",
               {"handle": S("e.g. r003"), "offset": I("first line (default 0)"),
                "limit": I(f"lines per page (default {PAGE_LINES})"),
                "contains": S("only lines containing this text")}, ["handle"]),
    local_spec("notes_read", "Read your scratchpad notes.md (goal, progress, open items).", {}),
    local_spec("notes_write",
               f"Update your scratchpad. mode 'append' adds text; 'replace' rewrites it (keep it under {NOTES_MAX_CHARS} chars).",
               {"text": S("note text"), "mode": {"type": "string", "enum": ["append", "replace"]}}, ["text"]),
    local_spec("memory_search",
               "Search long-term memory of customer facts (preferences, agreements, past issues). Persists across sessions.",
               {"customer": S("customer name"), "query": S("what you want to know"), "limit": I("max results")}),
    local_spec("memory_write",
               "Save a durable fact about a customer (contact, preference, agreement, recurring issue). Not for transient order data.",
               {"customer": S("customer name"), "fact": S("one self-contained fact"), "tags": S("optional keywords")},
               ["customer", "fact"]),
    local_spec("memory_update",
               "Correct or replace a stored memory by id instead of adding a duplicate.",
               {"id": I("memory id"), "fact": S("the new text of the fact")}, ["id", "fact"]),
]
LOCAL_NAMES = {s["name"] for s in LOCAL_SPECS}


class Context:
    """Everything the agent keeps outside the model's window, plus the policies that manage the window."""

    def __init__(self, hub, run_id, compact_at=COMPACT_AT, keep_steps=KEEP_STEPS, stale_steps=STALE_STEPS,
                 max_inline=MAX_INLINE_CHARS, memory=None, on_demand=True):
        self.hub, self.run_id = hub, run_id
        self.dir = CTX_DIR / run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.notes_path = self.dir / "notes.md"
        self.handles = Handles(self.dir / "results")
        self.memory = memory or Memory()
        self.compact_at, self.keep_steps, self.stale_steps = compact_at, keep_steps, stale_steps
        self.max_inline = max_inline
        self.on_demand = on_demand
        self.loaded = {} if on_demand else dict(hub.tools)      # exposed name -> RemoteTool
        self.call_info = {}                                      # call_id -> (tool, args short, handle|None)
        self.compactions = []                                    # log of what each compaction did
        self.next_compact = compact_at                           # raised after a compaction so it cannot thrash
        self.meter = []                                          # per-step budget rows

    # ---------------------------------------------------------------- what the model sees
    def tool_specs(self):
        return LOCAL_SPECS + [t.spec() for t in self.loaded.values()]

    def instructions(self):
        servers = Counter(t.server for t in self.hub.tools.values())
        catalog = ", ".join(f"{s} ({n})" for s, n in servers.items())
        notes = [f"- {n}: {short(i, 160)}" for n, i in self.hub.instructions.items() if i]
        return INSTRUCTIONS.format(today=date.today().isoformat(), n=len(self.hub.tools), catalog=catalog,
                                   server_notes="\n".join(notes), mode=(
            "You start with no business tools. Call search_tools(query) to find and load the ones you need; "
            "loaded tools are callable from the next step." if self.on_demand else
            "All tools are already loaded."))

    # ---------------------------------------------------------------- local tool dispatch
    def run_local(self, name, a):
        try:
            if name == "search_tools":
                return self.search_tools(a.get("query", ""))
            if name == "read_result":
                return self.handles.read(a.get("handle", ""), a.get("offset", 0), a.get("limit", PAGE_LINES),
                                         a.get("contains"))
            if name == "notes_read":
                return {"ok": True, "data": self.notes()}
            if name == "notes_write":
                return self.notes_write(a.get("text", ""), a.get("mode", "append"))
            if name == "memory_search":
                rows = self.memory.search(a.get("customer"), a.get("query"), a.get("limit", MEMORY_TOP_K))
                return {"ok": True, "data": rows or "no matching memories"}
            if name == "memory_write":
                return self.memory.write(a["customer"], a["fact"], a.get("tags", ""))
            if name == "memory_update":
                return self.memory.update(int(a["id"]), a["fact"])
        except KeyError as e:
            return {"ok": False, "error": f"missing argument {e}"}
        except (TypeError, ValueError) as e:
            return {"ok": False, "error": f"invalid arguments: {e}"}
        return {"ok": False, "error": f"unknown local tool {name}"}

    def search_tools(self, query):
        pool = [t for t in self.hub.tools.values()]
        docs = [f"{t.exposed} {t.name} {t.name} {t.name} {t.server} {t.description} "
                + " ".join(((t.schema or {}).get("properties") or {}).keys()) for t in pool]
        scores = bm25(query, docs)
        ranked = sorted(zip(scores, pool), key=lambda p: -p[0])
        top = ranked[0][0] if ranked else 0
        ranked = [(s, t) for s, t in ranked if s > 0 and s >= 0.5 * top][:5]      # drop weak, noisy matches
        if not ranked:
            return {"ok": True, "data": {"loaded": [], "hint": "no tool matched; try different words. "
                                         f"Servers: {', '.join(sorted({t.server for t in pool}))}"}}
        out = []
        for _, t in ranked:
            self.loaded[t.exposed] = t
            props = ", ".join(((t.schema or {}).get("properties") or {}).keys())
            out.append({"name": t.exposed, "does": short(t.description, 140), "args": props})
        return {"ok": True, "data": {"loaded": out, "note": "now callable from the next step"}}

    def notes(self):
        return self.notes_path.read_text(encoding="utf-8") if self.notes_path.exists() else ""

    def notes_write(self, text, mode):
        current = self.notes()
        new = text if mode == "replace" else (current.rstrip() + "\n" + text).strip()
        if len(new) > NOTES_MAX_CHARS:
            return {"ok": False, "error": f"notes would be {len(new)} chars (max {NOTES_MAX_CHARS}). "
                                          "Condense and use mode='replace'."}
        self.notes_path.write_text(new + "\n", encoding="utf-8")
        return {"ok": True, "data": f"notes saved ({len(new)} chars)"}

    # ---------------------------------------------------------------- 2. hygiene
    def pack(self, call, result):
        """Result -> the string that goes into the context (full if small, summary + handle if big)."""
        payload = json.dumps(result, ensure_ascii=False, default=str)
        handle = None
        if call.name not in LOCAL_NAMES and len(payload) > self.max_inline:
            stub, handle = self.handles.stub_for_big(call.name, result, payload)
            payload = json.dumps(stub, ensure_ascii=False, default=str)
        self.call_info[call.call_id] = (call.name, short(call.arguments, 100), handle)
        return payload

    # ---------------------------------------------------------------- budget meter
    def measure(self, instructions, tools, items):
        system, tdefs = tok(instructions), tok(json.dumps(tools, default=str))
        hist = res = 0
        for it in items:
            if isinstance(it, dict) and it.get("type") == "function_call_output":
                res += tok(it["output"])
            else:
                hist += tok({k: v for k, v in it.items() if k != "encrypted_content"})
        return {"system": system, "tools": tdefs, "history": hist, "results": res}

    # ---------------------------------------------------------------- step structure
    @staticmethod
    def step_starts(items):
        """Indexes where a model step begins (a model output right after the user turn or after tool outputs)."""
        starts = []
        for i in range(1, len(items)):
            cur, prev = items[i], items[i - 1]
            cur_model = cur.get("type") in ("reasoning", "function_call", "message")
            prev_in = prev.get("type") == "function_call_output" or prev.get("role") == "user"
            if cur_model and prev_in:
                starts.append(i)
        return starts

    # ---------------------------------------------------------------- 3a. clear stale results
    def clear_stale(self, items):
        starts = self.step_starts(items)
        if len(starts) <= self.stale_steps:
            return items, 0
        limit = starts[-self.stale_steps]
        cleared, out = 0, []
        for i, it in enumerate(items):
            if i < limit and it.get("type") == "function_call_output" and '"cleared": true' not in it["output"] \
                    and len(it["output"]) > 400:
                tool, args, handle = self.call_info.get(it["call_id"], ("tool", "", None))
                handle = handle or self.handles.put(tool, it["output"])
                self.call_info[it["call_id"]] = (tool, args, handle)
                stub = {"cleared": True, "handle": handle, "was": f"{tool}({args}) {len(it['output']):,} chars",
                        "digest": short(it["output"], 160),
                        "note": f"stale result removed from context; read_result('{handle}') to see it again"}
                it = {**it, "output": json.dumps(stub, ensure_ascii=False)}
                cleared += 1
            out.append(it)
        return out, cleared

    # ---------------------------------------------------------------- 3b. compaction
    def should_compact(self, items):
        m = self.measure("", [], items)
        return (m["history"] + m["results"] > self.next_compact
                and len(self.step_starts(items)) > self.keep_steps)

    def render(self, items):
        lines = []
        for it in items:
            t = it.get("type")
            if t == "function_call":
                lines.append(f"CALL {it['name']}({short(it.get('arguments', ''), 300)})")
            elif t == "function_call_output":
                tool, _, handle = self.call_info.get(it["call_id"], ("tool", "", None))
                lines.append(f"RESULT of {tool}{f' [handle {handle}]' if handle else ''}: {short(it['output'], 600)}")
            elif t == "message":
                text = " ".join(c.get("text", "") for c in it.get("content", []) if isinstance(c, dict))
                lines.append(f"ASSISTANT: {short(text, 600)}")
            elif it.get("role") == "user":
                text = it["content"] if isinstance(it["content"], str) else json.dumps(it["content"])
                if text.startswith("[CONTEXT COMPACTED"):             # earlier summary: keep only its summary part
                    text = text.split("SUMMARY OF EARLIER WORK:\n", 1)[-1].split("\n\nSTORED RESULTS", 1)[0]
                    lines.append(f"EARLIER SUMMARY (merge into yours): {text}")
                else:
                    lines.append(f"USER/CONTEXT: {text[:6000]}")
        return "\n".join(lines)

    async def compact(self, items, client, model, stats):
        starts = self.step_starts(items)
        cut = starts[-self.keep_steps]
        pinned, old, recent = items[0], items[1:cut], items[cut:]
        before = self.measure("", [], items)
        for it in old:                                        # archive every old result before dropping it
            if it.get("type") == "function_call_output":
                tool, args, handle = self.call_info.get(it["call_id"], ("tool", "", None))
                if handle is None:
                    self.call_info[it["call_id"]] = (tool, args, self.handles.put(tool, it["output"]))
        catalogue = [f"{h} {tool}({args})" for tool, args, h in self.call_info.values() if h][-40:]
        prompt = (SUMMARY_PROMPT + "\n\n=== CONVERSATION TO SUMMARISE ===\n" + self.render(old)
                  + "\n\n=== CURRENT NOTES.MD ===\n" + (self.notes() or "(empty)"))
        r = await asyncio.to_thread(client.responses.create, model=model, input=prompt, max_output_tokens=1800)
        if r.usage:
            stats.tokens_in += r.usage.input_tokens
            stats.tokens_out += r.usage.output_tokens
            stats.compaction_tokens = getattr(stats, "compaction_tokens", 0) + r.usage.input_tokens + r.usage.output_tokens
        summary = r.output_text.strip()
        recap = ("[CONTEXT COMPACTED. Earlier steps were summarised to save space. The original task above "
                 "is verbatim.]\n\nSUMMARY OF EARLIER WORK:\n" + summary
                 + "\n\nSTORED RESULTS (read_result(handle) to re-open):\n" + "\n".join(catalogue)
                 + "\n\nYOUR NOTES.MD (re-read after compaction):\n" + (self.notes() or "(empty)")
                 + "\n\nContinue with the open items. Do not repeat work listed as done.")
        new_items = [pinned, {"role": "user", "content": recap}, *recent]
        after = self.measure("", [], new_items)
        self.compactions.append({"step": stats.steps, "items_before": len(items), "items_after": len(new_items),
                                 "tokens_before": before["history"] + before["results"],
                                 "tokens_after": after["history"] + after["results"],
                                 "summary_chars": len(summary), "summary": summary})
        # only compact again after the context has grown by half a threshold: a summary is never free
        self.next_compact = max(self.compact_at, after["history"] + after["results"] + self.compact_at // 2)
        return new_items, summary


INSTRUCTIONS = """You are Desk, an autonomous assistant for Mainspring Supply, an industrial parts
distributor. Today is {today}.
Work in a loop: decide the next step, call tools, read the results, continue until the task is
completely done, then reply with a final summary and NO tool calls.
- Use tools for every fact; never invent data. If a tool returns an error, read it and adapt.
- Never claim you did something (sent, changed, saved) unless a tool result confirms it.
- State any assumption you made. Final summary: what you did, results, anything you could not verify.

Working with limited context:
- {n} business tools exist across: {catalog}. {mode}
- Large tool results are replaced by a summary and a handle (rNNN). Use read_result(handle, offset, limit,
  contains) for the part you need. Do not re-run a tool just to see a result again.
- Keep a scratchpad: after each milestone call notes_write (goal, rules, what is done with IDs, what is
  open). After the conversation is compacted, the summary and your notes are the source of truth.
- Long-term memory holds durable customer facts across sessions. Memory relevant to the task may already be
  given below. Use memory_search if you need more, memory_write for new durable facts (preferences,
  contacts, agreements), and memory_update to correct a stored fact rather than adding a duplicate.
{server_notes}"""

SUMMARY_PROMPT = """You compress an agent's earlier work so it can continue with a much smaller context.
Write a faithful summary. Never invent. Keep every identifier (order ids, SKUs, customer names, handles,
memory ids, file names, numbers, dates) exactly as written. Use these sections, terse bullets:
GOAL: what the user asked for, in one or two lines.
RULES: every instruction about format, codewords, tone or constraints, VERBATIM.
DECISIONS: choices made and why.
DONE: what is completed, with the ids and key results (status, dates, quantities).
OPEN ITEMS: what remains, in order.
Maximum 300 words. Do not copy tool output: keep only the ids and values needed later (full results are stored
and can be re-opened by handle). Merge any EARLIER SUMMARY into yours instead of repeating it. If notes and
the conversation disagree, trust the most recent. Do not add a handles section; it is added separately."""


def short(text, n=110):
    return c8.short(text, n)


# ==========================================================================
# The agent loop (Challenge 8's, plus the six pieces)
# ==========================================================================

async def agent_loop(task, client, model, hub, limits, ctx, verbose=True):
    stats = c8.Stats()
    stats.compaction_tokens = 0
    injected, total_mem = ctx.memory.relevant_to(task)
    opening = task
    if injected:
        opening += ("\n\n[Relevant long-term memory (retrieved because the task mentions these customers/ids; "
                    "use memory_update to correct)]\n"
                    + "\n".join(f"- #{m['id']} {m['customer']}: {m['fact']}" for m in injected))
    if not ctx.notes():
        ctx.notes_path.write_text(f"# Goal\n{task}\n\n# Progress\n(nothing yet)\n", encoding="utf-8")
    else:
        opening += "\n\n[Resumed run. Your notes.md from before:]\n" + ctx.notes()
    if verbose:
        print(f"  memory: {len(injected)} of {total_mem} stored facts injected"
              f"{' (' + str(tok(opening) - tok(task)) + ' tokens)' if injected else ''}")
    items = [{"role": "user", "content": opening}]
    seen, final, reason = {}, None, None
    while True:
        reason = c8.stop_reason(stats, limits)
        if reason:
            break
        items, cleared = ctx.clear_stale(items)
        note = f"cleared {cleared} stale result(s)" if cleared else ""
        if ctx.should_compact(items):
            n_before = len(items)
            items, _ = await ctx.compact(items, client, model, stats)
            seen.clear()                                    # earlier results are gone from view: allow re-calls
            c = ctx.compactions[-1]
            note = (f"COMPACTED {n_before}->{len(items)} items, history "
                    f"{c['tokens_before']:,}->{c['tokens_after']:,} tok")
        instructions, tools = ctx.instructions(), ctx.tool_specs()
        parts = ctx.measure(instructions, tools, items)
        est = sum(parts.values())
        response = await asyncio.to_thread(
            client.responses.create, model=model, instructions=instructions, input=items,
            tools=tools, parallel_tool_calls=limits.parallel)
        stats.steps += 1
        u = response.usage
        step_in, step_out = (u.input_tokens, u.output_tokens) if u else (0, 0)
        stats.tokens_in += step_in
        stats.tokens_out += step_out
        stats.last_input = step_in
        scale = step_in / est if est and step_in else 1.0
        row = {"step": stats.steps, "input": step_in, "output": step_out, "estimate": est,
               **{k: round(v * scale) for k, v in parts.items()}, "tools_loaded": len(ctx.loaded) + len(LOCAL_SPECS),
               "note": note}
        ctx.meter.append(row)
        calls = [o for o in response.output if o.type == "function_call"]
        step = {"step": stats.steps, "tokens_in": step_in, "tokens_out": step_out, "total_tokens": stats.tokens,
                "elapsed_s": round(stats.elapsed, 1), "calls": [], "budget": row}
        if verbose:
            print(f"step {stats.steps:>2} | in {step_in:>6,} = sys {row['system']:>4,} + tools {row['tools']:>5,} "
                  f"+ hist {row['history']:>5,} + results {row['results']:>5,} | out {step_out:>4,} | "
                  f"{len(ctx.loaded) + len(LOCAL_SPECS):>2} defs | "
                  f"{'FINAL' if not calls else str(len(calls)) + ' call(s)'} {('| ' + note) if note else ''}")
        if not calls:
            final, reason = response.output_text.strip(), "finished (model returned no tool calls)"
            stats.trace.append(step)
            break
        items += [o.model_dump(exclude_none=True) for o in response.output]

        async def one(call):
            try:
                args = json.loads(call.arguments or "{}")
            except json.JSONDecodeError:
                return {"ok": False, "error": "arguments were not valid JSON"}
            if call.name in LOCAL_NAMES:
                return ctx.run_local(call.name, args)
            key = (call.name, json.dumps(args, sort_keys=True))
            if key in seen:
                stats.repeats += 1
                return {"ok": False, "error": "You already made this exact call. Use the earlier result "
                        "(or read_result on its handle).", "earlier_result": seen[key]}
            if call.name not in ctx.loaded:
                hint = "call search_tools first" if call.name in hub.tools else "no such tool"
                return {"ok": False, "error": f"tool '{call.name}' is not loaded: {hint}"}
            result = await hub.call(call.name, args)
            seen[key] = short(json.dumps(result, default=str), 300)
            return result

        results = await asyncio.gather(*(one(c) for c in calls))
        for call, result in zip(calls, results):
            payload = ctx.pack(call, result)
            stats.tool_calls += 1
            stats.tool_errors += not result["ok"]
            items.append({"type": "function_call_output", "call_id": call.call_id, "output": payload})
            status = "ok" if result["ok"] else f"ERROR {short(result['error'], 60)}"
            big = " [stored as handle]" if '"truncated": true' in payload else ""
            step["calls"].append({"tool": call.name, "arguments": call.arguments, "status": status,
                                  "result_chars": len(payload)})
            if verbose:
                print(f"         {call.name:<34} {short(call.arguments, 50):<52} -> {status}, {len(payload):,} chars{big}")
        stats.trace.append(step)

    if final is None:
        if verbose:
            print(f"\nSTOPPED: {reason}. Asking for a progress report (no tools).")
        items.append({"role": "user", "content": f"STOP. The run was halted: {reason}. Do not call tools. "
                      "Report honestly what you completed, what you did not verify, and what remains."})
        wrap = await asyncio.to_thread(client.responses.create, model=model, instructions=ctx.instructions(),
                                       input=items, tools=ctx.tool_specs(), tool_choice="none")
        if wrap.usage:
            stats.tokens_in += wrap.usage.input_tokens
            stats.tokens_out += wrap.usage.output_tokens
        final = wrap.output_text.strip()
    return final, reason, stats, items


def print_meter(ctx, stats):
    rows = ctx.meter
    if not rows:
        return
    tot = {k: sum(r[k] for r in rows) for k in ("input", "system", "tools", "history", "results")}
    print("\nBUDGET METER (input tokens re-sent to the model, summed over all steps)")
    print(f"  {'total input':<14}{tot['input']:>10,}")
    for k in ("system", "tools", "history", "results"):
        print(f"  {k:<14}{tot[k]:>10,}   {tot[k] / max(tot['input'], 1):>5.0%}")
    if ctx.compactions:
        c = sum(1 for _ in ctx.compactions)
        print(f"  compactions   {c}  (summariser cost {getattr(stats, 'compaction_tokens', 0):,} tokens, already in the run total)")
    price = os.environ.get("INPUT_COST_PER_1M"), os.environ.get("OUTPUT_COST_PER_1M")
    try:
        cost = stats.tokens_in * float(price[0]) / 1e6 + stats.tokens_out * float(price[1]) / 1e6
        if cost > 0:
            print(f"  estimated cost  {cost:,.4f}  (INPUT/OUTPUT_COST_PER_1M from .env)")
    except (TypeError, ValueError):
        pass


async def run_task(task, args, hub=None, quiet=False):
    limits = c8.Limits(args.max_steps, args.token_budget, args.timeout, args.max_repeats,
                       not getattr(args, "sequential", False))
    run_id = args.run_id or datetime.now().strftime("c9-%Y%m%d-%H%M%S")
    client, model = c8.gpt()
    async with AsyncExitStack() as stack:
        if hub is None:
            hub = await stack.enter_async_context(c8.McpHub(args.config, args.allow_destructive))
        ctx = Context(hub, run_id, args.compact_at, args.keep_steps, args.stale_steps, args.max_inline,
                      on_demand=not args.all_tools)
        if not quiet:
            c8.print_connections(hub)
            print(f"RUN {run_id}  tools: {len(hub.tools)} available, "
                  f"{'ALL loaded up front' if args.all_tools else str(len(LOCAL_SPECS)) + ' local defs up front, rest on demand'}"
                  f"\nTASK: {task}")
        final, reason, stats, items = await agent_loop(task, client, model, hub, limits, ctx, verbose=not quiet)
    summary = {"run_id": run_id, "task": task, "config": str(args.config), "stop_reason": reason,
               "model_steps": stats.steps, "tool_calls": stats.tool_calls, "tool_errors": stats.tool_errors,
               "tokens_in": stats.tokens_in, "tokens_out": stats.tokens_out, "elapsed_s": round(stats.elapsed, 1),
               "compactions": ctx.compactions, "meter": ctx.meter, "final_answer": final, "trace": stats.trace}
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    path = TRACE_DIR / f"{run_id}.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    if not quiet:
        print("\n" + "=" * 78 + f"\n{final}\n" + "=" * 78)
        print(f"stop reason : {reason}\nmodel steps : {stats.steps}   tool calls: {stats.tool_calls} "
              f"(errors {stats.tool_errors}, repeats {stats.repeats})")
        print(f"tokens      : {stats.tokens_in:,} in / {stats.tokens_out:,} out = {stats.tokens:,}")
        print(f"elapsed     : {stats.elapsed:.1f}s\ntrace       : {path}\nnotes       : {ctx.notes_path}")
        print_meter(ctx, stats)
    return summary, ctx, stats, items, final


# ==========================================================================
# compare: Challenge 8 loop vs this loop on the same long task
# ==========================================================================

TASK = ("RULES: (1) end your final answer with the codeword BLUE-HERON-7. (2) Be terse. "
        "TASK: for each order MS-10001 to MS-10015, in order, do exactly this: get that order's record in one step, "
        "then in the NEXT step search the policies with a query about that order's status "
        "(never batch calls, one tool call per step). After all 15, list each order id with its status.")


async def cmd_compare(args):
    client, model = c8.gpt()
    print(f"COMPARE on the five-server config (50+ tools). Task:\n  {TASK}\n")
    limits = c8.Limits(max_steps=60, token_budget=3_000_000, timeout_s=1500, max_repeats=6, parallel=False)
    task8 = TASK.replace("get that order's record", "call get_order").replace("search the policies", "call search_policies")
    results = {}
    async with c8.McpHub(FIVE) as hub:
        print(f"  {len(hub.tools)} tools discovered\n--- A: Challenge 8 loop (all definitions, raw history) ---")
        final, reason, st, items = await c8.agent_loop(task8, client, model, hub, limits, verbose=False)
        results["A"] = dict(steps=st.steps, tin=st.tokens_in, tout=st.tokens_out, final=final, reason=reason,
                            per_step=[s["tokens_in"] for s in st.trace], items=items)
        print(f"  stop: {reason}; steps {st.steps}; tokens {st.tokens:,}")

        print("\n--- B: Challenge 9 loop (on-demand tools, hygiene, compaction, notes) ---")
        ns = argparse.Namespace(config=FIVE, allow_destructive=False, max_steps=60, token_budget=3_000_000,
                                timeout=1500, max_repeats=6, sequential=True, run_id=None, compact_at=args.compact_at,
                                keep_steps=KEEP_STEPS, stale_steps=STALE_STEPS, max_inline=MAX_INLINE_CHARS,
                                all_tools=False)
        summary, ctx, st9, items9, final9 = await run_task(task8, ns, hub=hub)
        results["B"] = dict(steps=st9.steps, tin=st9.tokens_in, tout=st9.tokens_out, final=final9, reason=summary["stop_reason"],
                            per_step=[s["tokens_in"] for s in st9.trace], items=items9)

    print("\n" + "=" * 78 + "\nRESULT\n" + "=" * 78)
    print(f"  {'':<34}{'A: challenge 8':>16}{'B: challenge 9':>16}")
    a, b = results["A"], results["B"]
    for label, key in [("model steps", "steps"), ("input tokens", "tin"), ("output tokens", "tout")]:
        print(f"  {label:<34}{a[key]:>16,}{b[key]:>16,}")
    print(f"  {'total tokens':<34}{a['tin'] + a['tout']:>16,}{b['tin'] + b['tout']:>16,}")
    print(f"  {'ends with codeword BLUE-HERON-7':<34}{str('BLUE-HERON-7' in a['final'][-60:]):>16}{str('BLUE-HERON-7' in b['final'][-60:]):>16}")
    ids = [f"MS-{n}" for n in range(10001, 10016)]
    print(f"  {'order ids listed in final answer':<34}{sum(i in a['final'] for i in ids):>13}/15{sum(i in b['final'] for i in ids):>13}/15")
    print("\n  input tokens at selected steps (context size re-read each step):")
    print(f"  {'step':>6}{'A':>12}{'B':>12}")
    for s in (1, 2, 5, 10, 15, 20, 25, 30):
        if s <= min(len(a['per_step']), len(b['per_step'])):
            print(f"  {s:>6}{a['per_step'][s - 1]:>12,}{b['per_step'][s - 1]:>12,}")
    saved = 1 - (b["tin"] + b["tout"]) / (a["tin"] + a["tout"])
    print(f"\n  token saving: {saved:.0%}")
    print("\n  B final answer:\n" + "\n".join("    " + l for l in b["final"].splitlines()))
    # recall test after the run, on B's context (post-compaction) and A's
    for tag in ("A", "B"):
        items = results[tag]["items"] + [{"role": "assistant", "content": results[tag]["final"]},
                                          {"role": "user", "content": "Quote the RULES from my original instruction word for word, and say how many orders you checked."}]
        r = await asyncio.to_thread(client.responses.create, model=model, input=items)
        print(f"\n  [{tag}] 'quote my original RULES' ->\n    {short(r.output_text, 300)}")


# ==========================================================================
# small commands
# ==========================================================================

async def cmd_tools(args):
    client, model = c8.gpt()
    async with c8.McpHub(args.config) as hub:
        ctx = Context(hub, "c9-tools-probe", on_demand=True)
        full = [t.spec() for t in hub.tools.values()]
        print(f"{len(hub.tools)} tools discovered")
        print(f"  all definitions up front : {tok(json.dumps(full)):>7,} tokens (est.)  on EVERY model call")
        print(f"  7 local tool definitions : {tok(json.dumps(LOCAL_SPECS)):>7,} tokens (est.)")
        for q in args.query or ["order status", "send an email draft", "read a file", "remember something", "convert a web page"]:
            res = ctx.search_tools(q)["data"]
            names = [x["name"] for x in res.get("loaded", [])]
            cost = tok(json.dumps([hub.tools[n].spec() for n in names])) if names else 0
            print(f"  search_tools({q!r}) -> {names}  ({cost:,} tokens loaded)")
            ctx.loaded.clear()
    import shutil
    shutil.rmtree(ctx.dir, ignore_errors=True)


def cmd_memory(args):
    mem = Memory()
    if args.action == "add":
        print(mem.write(args.customer, " ".join(args.text)))
    elif args.action == "search":
        for r in mem.search(args.customer, " ".join(args.text) or None):
            print(f"  #{r['id']} {r['customer']}: {r['fact']}  ({r['updated']})")
    else:
        for r in mem.rows():
            print(f"  #{r['id']} {r['customer']}: {r['fact']}  ({r['updated']})")


def main():
    p = argparse.ArgumentParser(description="Challenge 9: context engineering and memory")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--config", default=FIVE, help="servers config (default: five servers)")
        sp.add_argument("--allow-destructive", action="store_true")
        sp.add_argument("--max-steps", type=int, default=40)
        sp.add_argument("--token-budget", type=int, default=1_500_000)
        sp.add_argument("--timeout", type=float, default=900)
        sp.add_argument("--max-repeats", type=int, default=4)
        sp.add_argument("--sequential", action="store_true", help="one tool call per model step")
        sp.add_argument("--run-id", default=None, help="reuse a run folder (resumes its notes.md)")
        sp.add_argument("--compact-at", type=int, default=COMPACT_AT, help="history tokens that trigger compaction")
        sp.add_argument("--keep-steps", type=int, default=KEEP_STEPS)
        sp.add_argument("--stale-steps", type=int, default=STALE_STEPS)
        sp.add_argument("--max-inline", type=int, default=MAX_INLINE_CHARS, help="chars before a result is stored as a handle")
        sp.add_argument("--all-tools", action="store_true", help="load every definition up front (turns tool search off)")
    r = sub.add_parser("run"); common(r); r.add_argument("task", nargs="+")
    c = sub.add_parser("compare"); c.add_argument("--compact-at", type=int, default=COMPACT_AT)
    t = sub.add_parser("tools"); t.add_argument("--config", default=FIVE); t.add_argument("query", nargs="*")
    m = sub.add_parser("memory"); m.add_argument("action", choices=["list", "search", "add"])
    m.add_argument("--customer"); m.add_argument("text", nargs="*")
    a = p.parse_args()
    if a.command == "run":
        asyncio.run(run_task(" ".join(a.task), a))
    elif a.command == "compare":
        asyncio.run(cmd_compare(a))
    elif a.command == "tools":
        asyncio.run(cmd_tools(a))
    else:
        cmd_memory(a)


if __name__ == "__main__":
    main()
