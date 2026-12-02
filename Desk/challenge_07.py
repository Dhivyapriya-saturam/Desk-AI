"""Challenge 7: the agent loop, from scratch (no frameworks).

    python challenge_07.py run "task"                    run the agent on a task
    python challenge_07.py run --plan "task"             stretch: agent writes a todo plan first
    python challenge_07.py run --max-steps 5 --token-budget 30000 --timeout 60 "task"
    python challenge_07.py selftest                      offline tests of every stop condition

The loop (see agent_loop):  call model with history + tools -> if it asked for tools, run
them, append the results, go again -> otherwise it is finished.
Stop conditions: max steps, token budget, cost budget, wall-clock timeout, repeated call.

Tools = Challenge 6 tools + find_orders + track_shipment (3rd-party glue) + draft_email
(write tool: saves to Desk/outbox/, sends nothing) + update_plan (stretch).
Retrieval is just another tool (search_policies): the agent decides when and what to search.

Every run prints a step-by-step trace and saves it to Desk/output/traces/<run_id>.json.
"""
import argparse
import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

import challenge_06 as c6
import carrier_glue

HERE = Path(__file__).resolve().parent
OUTBOX = HERE / "outbox"
TRACE_DIR = HERE / "output" / "traces"
STATUSES = ["processing", "backordered", "shipped", "delivered", "cancelled", "returned"]


# ==========================================================================
# New tools
# ==========================================================================

# ---- find_orders: list orders by customer / status (Challenge 6 could only fetch by id) ----

class FindOrdersArgs(c6.Strict):
    customer: str | None = Field(default=None, max_length=100)
    statuses: list[Literal[tuple(STATUSES)]] | None = None
    min_days_since_order: int | None = Field(default=None, ge=0)
    limit: int | None = Field(default=None, ge=1, le=100)


def _matches_customer(query: str, name: str) -> bool:
    """'Apex Industries' ~ 'Apex Industrial Services': every query word shares a
    5-letter prefix (or is equal, for short words) with a word in the name."""
    ignore = {"inc", "co", "ltd", "llc", "the", "and", "&"}
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower())]
    for q in re.findall(r"[a-z0-9]+", query.lower()):
        if q in ignore:
            continue
        if not any(w == q or (len(q) >= 5 and len(w) >= 5 and w[:5] == q[:5]) for w in words):
            return False
    return True


def find_orders(args: FindOrdersArgs):
    with c6.db() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY order_date")]
    customers = sorted({r["customer"] for r in rows})
    matched = [c for c in customers if not args.customer or _matches_customer(args.customer, c)]
    if args.customer and not matched:
        raise c6.ToolError("not_found", f"No customer matches '{args.customer}'.",
                           known_customers=customers)
    today = date.today()
    out = []
    for r in rows:
        if r["customer"] not in matched:
            continue
        if args.statuses and r["status"] not in args.statuses:
            continue
        r["days_since_order"] = (today - date.fromisoformat(r["order_date"])).days
        if args.min_days_since_order is not None and r["days_since_order"] < args.min_days_since_order:
            continue
        out.append(r)
    limit = args.limit or 50
    return {"matched_customers": matched, "as_of": today.isoformat(), "total": len(out),
            "returned": min(len(out), limit), "orders": out[:limit],
            "note": "Line items are not included; use get_order for each order you need."}


# ---- draft_email: the write tool. Saves a file, sends nothing. ----

class DraftEmailArgs(c6.Strict):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)


def draft_email(args: DraftEmailArgs):
    folder = OUTBOX / RUN["id"]
    folder.mkdir(parents=True, exist_ok=True)
    n = len(list(folder.glob("*.md"))) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", args.subject.lower()).strip("-")[:50] or "draft"
    path = folder / f"{n:02d}-{slug}.md"            # name built only from [a-z0-9-]: no traversal
    path.write_text(f"To: {args.to}\nSubject: {args.subject}\nStatus: DRAFT - NOT SENT\n"
                    f"Created: {datetime.now().isoformat(timespec='seconds')}\n\n{args.body}\n",
                    encoding="utf-8")
    return {"saved": str(path.relative_to(HERE)), "sent": False,
            "note": "Draft saved to the outbox. Nothing was sent."}


# ---- update_plan: stretch todo list ----

class PlanItem(c6.Strict):
    step: str = Field(min_length=1, max_length=300)
    status: Literal["pending", "in_progress", "done", "skipped"]


class UpdatePlanArgs(c6.Strict):
    items: list[PlanItem] = Field(min_length=1, max_length=30)


def update_plan(args: UpdatePlanArgs):
    RUN["plan"] = [i.model_dump() for i in args.items]
    done = sum(i.status == "done" for i in args.items)
    return {"plan": RUN["plan"], "progress": f"{done}/{len(args.items)} done"}


def nullable(t, **extra):
    return {"type": [t, "null"], **extra}


NEW_TOOLS = [
    {
        "type": "function", "name": "find_orders", "strict": True,
        "description": (
            "List orders from the live order database, filtered by customer and/or status. "
            "Customer matching is fuzzy ('Apex Industries' finds 'Apex Industrial Services'); the "
            "result says which customer names matched, so report that interpretation. Returns "
            "id, customer, status, order/ship/delivery dates, carrier, total and days_since_order "
            "for each order, but NOT line items: call get_order for each order whose items you need. "
            "There is no promised-delivery date in the database; if a task says 'delayed', decide "
            "and state a definition (e.g. unshipped and older than N days, or shipped but not "
            "delivered after N days)."),
        "parameters": {
            "type": "object", "additionalProperties": False,
            "required": ["customer", "statuses", "min_days_since_order", "limit"],
            "properties": {
                "customer": nullable("string", description="Customer name or part of it; null = all."),
                "statuses": {"type": ["array", "null"], "items": {"type": "string", "enum": STATUSES},
                             "description": "Only these statuses; null = all."},
                "min_days_since_order": nullable("integer", description="Only orders at least this old."),
                "limit": nullable("integer", description="Max orders returned, 1-100 (default 50)."),
            },
        },
    },
    {
        "type": "function", "name": "draft_email", "strict": True,
        "description": (
            "Save an email DRAFT to the outbox for a human to review. It never sends anything. "
            "Write one draft per recipient/order as the task requires. Put the full text in body "
            "(greeting, facts, policy citation, sign-off as 'Mainspring Supply Customer Service'). "
            "Only state facts you got from tools in this run. Returns the saved file path."),
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["to", "subject", "body"],
            "properties": {
                "to": {"type": "string", "description": "Recipient email, or the customer name if no email is known."},
                "subject": {"type": "string"},
                "body": {"type": "string", "description": "Plain-text email body."},
            },
        },
    },
    carrier_glue.SPEC,
]

PLAN_TOOL = {
    "type": "function", "name": "update_plan", "strict": True,
    "description": (
        "Write or update your todo list for this task. Call it FIRST with every step you intend "
        "to take (status 'pending'), then again whenever a step's status changes. Send the whole "
        "list each time. It is your working memory; it does nothing else."),
    "parameters": {
        "type": "object", "additionalProperties": False, "required": ["items"],
        "properties": {"items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["step", "status"],
            "properties": {"step": {"type": "string"},
                           "status": {"type": "string",
                                      "enum": ["pending", "in_progress", "done", "skipped"]}}}}},
    },
}

# Register the new tools with Challenge 6's executor (validation, structured errors, logging).
c6.REGISTRY.update({
    "find_orders": (FindOrdersArgs, find_orders),
    "draft_email": (DraftEmailArgs, draft_email),
    "track_shipment": (carrier_glue.TrackShipmentArgs, carrier_glue.track_shipment),
    "update_plan": (UpdatePlanArgs, update_plan),
})

RUN = {"id": "manual", "plan": None}   # per-run state for the outbox folder and the plan


# ==========================================================================
# The agent loop
# ==========================================================================

INSTRUCTIONS = """You are Desk, an autonomous assistant for Mainspring Supply, an industrial parts
distributor. Today is {today}.
Work in a loop: decide the next step, call tools, read the results, and continue until the task
is completely done. Then reply with a final summary and NO tool calls.
- Use tools for every fact: find_orders / get_order for orders, track_shipment for shipped orders,
  check_stock / search_catalog for products, search_policies for rules. Never invent data.
- search_policies is your knowledge base. Search when you need a rule; if the result doesn't
  answer the question, rephrase and search again. Quote clauses with their citation label.
- Every computed number must come from the calculate tool.
- When several lookups don't depend on each other, request them all in the same step.
- draft_email saves a draft for human review; nothing is sent. Never claim an email was sent.
- You are read-only for orders: you cannot cancel, change or place them.
- State any assumption you had to make (for example, how you defined "delayed").
- Final summary: what you did, results, drafts saved, assumptions, anything you could not verify.{plan}"""

PLAN_RULE = "\n- Before anything else, call update_plan with your full plan. Keep it updated."


@dataclass
class Limits:
    max_steps: int = 30              # model calls
    token_budget: int = 600_000      # input + output tokens across the run
    cost_budget: float | None = None # USD, needs INPUT/OUTPUT_COST_PER_1M in .env
    timeout_s: float = 600           # wall clock
    max_repeats: int = 3             # identical (tool, arguments) calls before stopping


@dataclass
class Stats:
    steps: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    repeats: int = 0
    last_input: int = 0              # input tokens of the latest model call (for look-ahead)
    started: float = field(default_factory=time.perf_counter)
    trace: list = field(default_factory=list)

    @property
    def tokens(self):
        return self.tokens_in + self.tokens_out

    @property
    def elapsed(self):
        return time.perf_counter() - self.started


def cost(stats):
    rate_in = float(os.getenv("INPUT_COST_PER_1M") or 0)
    rate_out = float(os.getenv("OUTPUT_COST_PER_1M") or 0)
    if not rate_in and not rate_out:
        return None
    return stats.tokens_in / 1e6 * rate_in + stats.tokens_out / 1e6 * rate_out


def stop_reason(stats, limits):
    if stats.steps >= limits.max_steps:
        return f"max steps reached ({limits.max_steps})"
    # Look ahead: the next call re-sends the whole history, so it costs at least as much
    # input as the last one. Stop BEFORE a call that would blow the budget, not after.
    projected = stats.tokens + stats.last_input
    if projected >= limits.token_budget:
        return (f"token budget: {stats.tokens:,} used, next step needs ~{stats.last_input:,} "
                f"more, budget {limits.token_budget:,}")
    spent = cost(stats)
    if limits.cost_budget is not None and spent is not None and spent >= limits.cost_budget:
        return f"cost budget exhausted (${spent:.4f} of ${limits.cost_budget:.4f})"
    if stats.elapsed >= limits.timeout_s:
        return f"timeout ({stats.elapsed:.0f}s of {limits.timeout_s:.0f}s)"
    if stats.repeats >= limits.max_repeats:
        return f"repeated identical tool calls ({stats.repeats})"
    return None


def canonical(arguments: str) -> str:
    try:
        return json.dumps(json.loads(arguments), sort_keys=True)
    except (json.JSONDecodeError, TypeError):
        return arguments or ""


def short(text, n=110):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def agent_loop(task, client, model, tools, instructions, limits, verbose=True):
    items = [{"role": "user", "content": task}]
    stats = Stats()
    seen = {}                                  # (tool, canonical args) -> first result summary
    final, reason = None, None

    while True:
        reason = stop_reason(stats, limits)
        if reason:
            break

        # 1) the model decides
        response = client.responses.create(model=model, instructions=instructions, input=items,
                                           tools=tools, parallel_tool_calls=True)
        stats.steps += 1
        usage = response.usage
        step_in, step_out = (usage.input_tokens, usage.output_tokens) if usage else (0, 0)
        stats.tokens_in += step_in
        stats.tokens_out += step_out
        stats.last_input = step_in
        calls = [o for o in response.output if o.type == "function_call"]
        step = {"step": stats.steps, "tokens_in": step_in, "tokens_out": step_out,
                "total_tokens": stats.tokens, "elapsed_s": round(stats.elapsed, 1), "calls": []}
        if verbose:
            print(f"\nstep {stats.steps:>2} | model {step_in:,} in / {step_out:,} out | "
                  f"run total {stats.tokens:,} tok | {stats.elapsed:.1f}s | "
                  f"{len(calls)} tool call(s)" if calls else
                  f"\nstep {stats.steps:>2} | model {step_in:,} in / {step_out:,} out | "
                  f"run total {stats.tokens:,} tok | {stats.elapsed:.1f}s | FINAL ANSWER")

        # 2) no tool calls -> the model says it is finished
        if not calls:
            final, reason = response.output_text.strip(), "finished (model returned no tool calls)"
            stats.trace.append(step)
            break

        # 3) run every requested call, append results, go again
        items += [o.model_dump(exclude_none=True) for o in response.output]
        for call in calls:
            key = (call.name, canonical(call.arguments))
            if key in seen:
                stats.repeats += 1
                result = {"ok": False, "error": {
                    "type": "repeated_call",
                    "message": "You already made this exact call in this run. Use the earlier "
                               "result instead of calling again.",
                    "earlier_result": seen[key]}}
            else:
                result = c6.execute(call.name, call.arguments, verbose=False)
                seen[key] = short(json.dumps(result, default=str), 300)
            payload = json.dumps(result, ensure_ascii=False, default=str)
            stats.tool_calls += 1
            stats.tool_errors += not result["ok"]
            items.append({"type": "function_call_output", "call_id": call.call_id, "output": payload})
            status = "ok" if result["ok"] else f"ERROR {result['error']['type']}"
            step["calls"].append({"tool": call.name, "arguments": call.arguments,
                                  "status": status, "result_chars": len(payload)})
            if verbose:
                print(f"   {call.name:<16} {short(call.arguments, 70):<72} -> {status}, "
                      f"{len(payload):,} chars")
            if call.name == "update_plan" and result["ok"] and verbose:
                for item in RUN["plan"]:
                    print(f"      [{item['status']:<11}] {short(item['step'], 90)}")
        stats.trace.append(step)

    # 4) stopped by a limit: ask for an honest progress report, no tools allowed
    if final is None:
        if verbose:
            print(f"\nSTOPPED: {reason}. Asking the model for a progress report (no tools).")
        items.append({"role": "user", "content":
                      f"STOP. The run was halted: {reason}. Do not call tools. Report honestly: "
                      "what you completed (with results), what you started but did not verify, "
                      "and what remains to be done."})
        wrap = client.responses.create(model=model, instructions=instructions, input=items,
                                       tools=tools, tool_choice="none")
        if wrap.usage:
            stats.tokens_in += wrap.usage.input_tokens
            stats.tokens_out += wrap.usage.output_tokens
        final = wrap.output_text.strip()
    return final, reason, stats


def run_task(task, limits, plan=False, verbose=True):
    client, model = c6.gpt()
    RUN["id"] = datetime.now().strftime("run-%Y%m%d-%H%M%S")
    RUN["plan"] = None
    tools = c6.TOOLS + NEW_TOOLS + ([PLAN_TOOL] if plan else [])
    instructions = INSTRUCTIONS.format(today=date.today().isoformat(), plan=PLAN_RULE if plan else "")
    if verbose:
        print(f"RUN {RUN['id']}  plan={'on' if plan else 'off'}  limits: steps={limits.max_steps} "
              f"tokens={limits.token_budget:,} timeout={limits.timeout_s:.0f}s "
              f"repeats={limits.max_repeats}")
        print(f"TASK: {task}")
    final, reason, stats = agent_loop(task, client, model, tools, instructions, limits, verbose)

    drafts = sorted((OUTBOX / RUN["id"]).glob("*.md")) if (OUTBOX / RUN["id"]).exists() else []
    spent = cost(stats)
    summary = {
        "run_id": RUN["id"], "task": task, "plan_tool": plan, "stop_reason": reason,
        "model_steps": stats.steps, "tool_calls": stats.tool_calls, "tool_errors": stats.tool_errors,
        "repeated_calls": stats.repeats, "tokens_in": stats.tokens_in, "tokens_out": stats.tokens_out,
        "cost_usd": spent, "elapsed_s": round(stats.elapsed, 1),
        "drafts": [str(d.relative_to(HERE)) for d in drafts], "final_plan": RUN["plan"],
        "final_answer": final, "trace": stats.trace,
    }
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    trace_path = TRACE_DIR / f"{RUN['id']}{'-plan' if plan else ''}.json"
    trace_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str))

    if verbose:
        print("\n" + "=" * 78)
        print(final)
        print("=" * 78)
        print(f"stop reason : {reason}")
        print(f"model steps : {stats.steps}   tool calls: {stats.tool_calls} "
              f"(errors {stats.tool_errors}, repeats {stats.repeats})")
        print(f"tokens      : {stats.tokens_in:,} in / {stats.tokens_out:,} out = {stats.tokens:,}"
              f"   cost: {'n/a (set INPUT/OUTPUT_COST_PER_1M in .env)' if spent is None else f'${spent:.4f}'}")
        print(f"elapsed     : {stats.elapsed:.1f}s")
        print(f"drafts      : {len(drafts)} in {OUTBOX / RUN['id'] if drafts else '(none)'}")
        print(f"trace       : {trace_path}")
    return summary


# ==========================================================================
# Offline self-test: every stop condition, with a scripted fake model (no API calls)
# ==========================================================================

class FakeModel:
    """Mimics client.responses.create. `script(step)` returns a list of (tool, args) or None."""
    def __init__(self, script, tokens_per_step=1000):
        self.script, self.n, self.tokens = script, 0, tokens_per_step
        self.responses = self

    def create(self, **kwargs):
        from types import SimpleNamespace as NS
        if kwargs.get("tool_choice") == "none":
            return NS(output=[], output_text="(progress report)", usage=NS(input_tokens=1, output_tokens=1))
        self.n += 1
        calls = self.script(self.n)
        usage = NS(input_tokens=self.tokens, output_tokens=0)
        if calls is None:
            return NS(output=[NS(type="message")], output_text="done", usage=usage)
        output = []
        for i, (name, args) in enumerate(calls):
            item = NS(type="function_call", name=name, arguments=json.dumps(args),
                      call_id=f"c{self.n}-{i}")
            item.model_dump = lambda exclude_none=True, it=item: {
                "type": "function_call", "name": it.name, "arguments": it.arguments, "call_id": it.call_id}
            output.append(item)
        return NS(output=output, output_text="", usage=usage)


def selftest(_args):
    tools, instr = c6.TOOLS + NEW_TOOLS, "test"

    def check(label, script, limits, expect):
        _, reason, stats = agent_loop("t", FakeModel(script), "fake", tools, instr, limits, verbose=False)
        ok = expect in reason
        print(f"  {'PASS' if ok else 'FAIL'}  {label:<34} -> {reason}  "
              f"(steps={stats.steps}, calls={stats.tool_calls})")
        return ok

    new_order = lambda n: [("get_order", {"order_id": f"MS-{10000 + n}"})]
    results = [
        check("finishes when no tool calls", lambda n: new_order(n) if n < 3 else None,
              Limits(), "finished"),
        check("max steps", new_order, Limits(max_steps=4), "max steps"),
        check("token budget", new_order, Limits(token_budget=5000), "token budget"),
        check("timeout", lambda n: (time.sleep(0.3), new_order(n))[1], Limits(timeout_s=1), "timeout"),
        check("repeated identical call", lambda n: [("get_order", {"order_id": "MS-10001"})],
              Limits(), "repeated"),
        check("tool errors don't crash the loop", lambda n: [("nope", {})] if n < 3 else None,
              Limits(), "finished"),
    ]
    print(f"\n{sum(results)}/{len(results)} stop-condition tests passed")


# ==========================================================================

def main():
    parser = argparse.ArgumentParser(description="Challenge 7: the agent loop")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run", help="run the agent on a task")
    p.add_argument("task", nargs="+")
    p.add_argument("--plan", action="store_true", help="stretch: give the agent a todo-list tool")
    p.add_argument("--max-steps", type=int, default=Limits.max_steps)
    p.add_argument("--token-budget", type=int, default=Limits.token_budget)
    p.add_argument("--cost-budget", type=float, default=None, help="USD (needs prices in .env)")
    p.add_argument("--timeout", type=float, default=Limits.timeout_s, help="seconds")
    p.add_argument("--max-repeats", type=int, default=Limits.max_repeats)
    sub.add_parser("selftest", help="offline tests of the stop conditions")
    args = parser.parse_args()
    if args.command == "selftest":
        selftest(args)
        return
    limits = Limits(args.max_steps, args.token_budget, args.cost_budget, args.timeout, args.max_repeats)
    run_task(" ".join(args.task), limits, plan=args.plan)


if __name__ == "__main__":
    main()
