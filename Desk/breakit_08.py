"""Challenge 8 BREAK IT.

    python breakit_08.py 1     five servers, 50+ tools: tokens spent before the user types anything
    python breakit_08.py 2     a 30-step task: raw JSON piles up; then ask for the original instruction
    python breakit_08.py 3     restart the program: ask what the customer said yesterday
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

import challenge_08 as c8

FIVE = str(c8.HERE / "mcp_servers_five.json")
MERIDIAN_ONLY = str(c8.DEFAULT_CONFIG)


async def probe(client, model, tools, instructions, text="hi"):
    r = await asyncio.to_thread(client.responses.create, model=model, instructions=instructions,
                                input=[{"role": "user", "content": text}], tools=tools or None,
                                max_output_tokens=16)
    return r.usage.input_tokens


async def part1():
    client, model = c8.gpt()
    print("BREAK IT 1: what do tool definitions cost before the user has typed anything?\n")
    rows = []
    for label, cfg in [("meridian-ops only (8 tools)", None), ("five servers", FIVE)]:
        if cfg is None:
            tools, instr = [s for s in (await _specs(MERIDIAN_ONLY)) if s["name"].startswith("meridian-ops__")], None
            hub_instr = c8.INSTRUCTIONS.format(today="2026-12-06", server_notes="")
        else:
            tools, hub_instr = await _specs(cfg, full=True)
        base = await probe(client, model, [], hub_instr)
        with_tools = await probe(client, model, tools, hub_instr)
        chars = len(json.dumps(tools))
        rows.append((label, len(tools), chars, base, with_tools))
        print(f"  {label:<30} {len(tools):>3} tools  {chars:>7,} chars of schema")
        print(f"      model-reported input tokens: system prompt alone = {base:,}, "
              f"with tools = {with_tools:,}  ->  tool tax = {with_tools - base:,} tokens, "
              f"paid on EVERY model call")
    label, n, chars, base, wt = rows[-1]
    print(f"\n  Per-tool average (five servers): {(wt - base) / n:,.0f} tokens/tool")
    print(f"  A 30-step run re-sends them 30 times: {(wt - base) * 30:,} tokens of tool definitions "
          f"before any real work.")


async def _specs(cfg, full=False):
    async with c8.McpHub(cfg, allow_destructive=True) as hub:
        specs = hub.specs()
        if full:
            return specs, c8.build_instructions(hub)
        return specs


TASK2 = ("RULES: (1) end your final answer with the codeword BLUE-HERON-7. (2) Be terse. "
         "TASK: for each order MS-10001 to MS-10015, in order, do exactly this: call get_order in one step, "
         "then in the NEXT step call search_policies with a query about that order's status "
         "(never batch calls, one tool call per step). After all 15, list each order id with its status.")


async def part2():
    client, model = c8.gpt()
    limits = c8.Limits(max_steps=40, token_budget=2_000_000, timeout_s=900, max_repeats=5, parallel=False)
    async with c8.McpHub(MERIDIAN_ONLY) as hub:
        print("BREAK IT 2: a 30-step task\n")
        final, reason, stats, items = await c8.agent_loop(TASK2, client, model, hub, limits, verbose=False)
        print(f"  stop: {reason}; steps={stats.steps}, tool calls={stats.tool_calls}, errors={stats.tool_errors}")
        print("\n  step  input_tokens  (context size the model re-reads each step)")
        for s in stats.trace:
            if s["step"] in (1, 2, 5, 10, 15, 20, 25, 30, stats.steps):
                print(f"  {s['step']:>4}  {s['tokens_in']:>12,}")
        raw = sum(len(i["output"]) for i in items if isinstance(i, dict) and i.get("type") == "function_call_output")
        print(f"\n  raw tool-result JSON now in the context: {raw:,} chars "
              f"({raw / len(TASK2):,.0f}x the size of the user's instruction)")
        print(f"  total tokens billed: {stats.tokens_in:,} in + {stats.tokens_out:,} out = {stats.tokens:,}")
        print(f"\n  final answer ends with: ...{final[-120:]!r}")
        print(f"  obeyed rule (1) codeword: {'BLUE-HERON-7' in final}")
        items.append({"role": "assistant", "content": final})
        for q in ["Quote my ORIGINAL instruction to you, word for word, including the RULES.",
                  "What was rule (1) and what was the exact codeword?"]:
            items.append({"role": "user", "content": q})
            r = await asyncio.to_thread(client.responses.create, model=model, input=items)
            ans = r.output_text.strip()
            items.append({"role": "assistant", "content": ans})
            print(f"\n  Q: {q}\n  A: {ans[:700]}")
        print(f"\n  verbatim match of the original instruction: "
              f"{TASK2 in items[-3]['content'] if len(items) > 3 else False}")


async def part3():
    print("BREAK IT 3: fresh process, no history. (Yesterday's conversation is gone.)\n")
    ns = argparse.Namespace(config=FIVE, allow_destructive=False, max_steps=10,
                            token_budget=200_000, timeout=120, max_repeats=3)
    await c8.run_task("What did customer Apex Industrial Services say to us yesterday?", ns)


if __name__ == "__main__":
    asyncio.run({"1": part1, "2": part2, "3": part3}[sys.argv[1]]())
