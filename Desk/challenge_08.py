"""Challenge 8: the Challenge 7 agent, rebuilt as an MCP CLIENT.

    python challenge_08.py tools                              connect, list every discovered tool
    python challenge_08.py run "task"                         run the agent on a task
    python challenge_08.py run --config mcp_servers_http.json "task"
    python challenge_08.py prompt delay-apology order_id=MS-10161     run a server-provided prompt
    python challenge_08.py resources                          list server-provided resources

This file contains NO business tools: no get_order, no check_stock, no draft_email, no SQL, no CSV.
Everything the agent can do is discovered at start-up from the servers listed in a config file
(default Desk/mcp_servers.json). Add a server to the file and the agent can use it, no code change.

What it does with a server (all generic, none of it knows what the tools are for):
  connect  -> stdio (launch a subprocess) or Streamable HTTP (URL + bearer token from an env var)
  discover -> tools/list, converted to the model's function schema, named "<server>__<tool>"
  call     -> tools/call, result (structured JSON when the server sends it) goes back to the model
  gate     -> a tool whose annotations say "destructive" is hidden unless --allow-destructive

The loop, limits and trace are the Challenge 7 ones (steps, token budget, timeout, repeats).
"""
import argparse
import asyncio
import json
import os
import re
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TRACE_DIR = HERE / "output" / "traces"
DEFAULT_CONFIG = HERE / "mcp_servers.json"
load_dotenv(ROOT / ".env")


# ==========================================================================
# MCP hub: connects to every configured server and exposes their tools
# ==========================================================================

def expand(value):
    """'${MERIDIAN_TOKEN}' -> value of that env var (so secrets stay out of the config file)."""
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v) for v in value]
    return value


def safe_name(server, tool):
    """Tool names the model API accepts: letters, digits, _ and -, max 64 chars."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", f"{server}__{tool}")[:64]


@dataclass
class RemoteTool:
    server: str
    name: str                    # the server's own name for it
    exposed: str                 # what the model sees
    description: str
    schema: dict
    read_only: bool | None
    destructive: bool | None

    @property
    def is_destructive(self):
        """MCP default: a tool that is not marked read-only is assumed destructive unless it
        says destructive_hint=False."""
        if self.read_only:
            return False
        return self.destructive is not False

    def spec(self):
        return {"type": "function", "name": self.exposed, "strict": False,
                "description": f"[{self.server}] {self.description}".strip(),
                "parameters": self.schema or {"type": "object", "properties": {}}}


class McpHub:
    def __init__(self, config_path, allow_destructive=False):
        self.config_path = Path(config_path)
        self.allow_destructive = allow_destructive
        self.stop = asyncio.Event()
        self.tasks = []
        self.clients = {}            # server name -> mcp Client
        self.instructions = {}       # server name -> its self-description
        self.tools = {}              # exposed name -> RemoteTool
        self.hidden = []             # destructive tools we refused to expose
        self.errors = {}             # server name -> why it did not connect
        self.versions = {}           # server name -> negotiated protocol version

    async def __aenter__(self):
        config = json.loads(self.config_path.read_text())
        servers = {n: c for n, c in config.get("mcpServers", {}).items() if not c.get("disabled")}
        # One task per server. A connection (especially stdio) must be opened and closed by the
        # SAME task, so each task owns its server for the whole run and closes it when told to.
        ready = [asyncio.Event() for _ in servers]
        self.tasks = [asyncio.create_task(self._own(n, expand(c), r))
                      for (n, c), r in zip(servers.items(), ready)]
        await asyncio.gather(*(r.wait() for r in ready))
        return self

    async def __aexit__(self, *exc):
        self.stop.set()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def _own(self, name, cfg, ready):
        try:
            async with AsyncExitStack() as stack:
                await self._connect(name, cfg, stack)
                ready.set()
                await self.stop.wait()
        finally:
            ready.set()

    async def _connect(self, name, cfg, stack):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters
        try:
            if "url" in cfg:
                import httpx2
                from mcp.client.streamable_http import streamable_http_client
                http = httpx2.AsyncClient(headers=cfg.get("headers", {}), timeout=120)
                target = streamable_http_client(cfg["url"], http_client=http)
            else:
                env = {k: v for k, v in (cfg.get("env") or {}).items()}
                target = StdioServerParameters(command=cfg["command"], args=cfg.get("args", []),
                                               env=env or None, cwd=cfg.get("cwd"))
            client = await asyncio.wait_for(
                stack.enter_async_context(Client(target)), timeout=cfg.get("timeout", 120))
            listed, cursor = [], None
            while True:                                    # tools/list is paginated
                page = await client.list_tools(cursor=cursor)
                listed += page.tools
                cursor = page.next_cursor
                if not cursor:
                    break
        except BaseException as e:                         # one bad server must not kill the agent
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            self.errors[name] = f"{type(e).__name__}: {e}"[:300]
            return
        self.clients[name] = client
        self.versions[name] = client.protocol_version
        self.instructions[name] = client.instructions
        for t in listed:
            ann = t.annotations
            rt = RemoteTool(name, t.name, safe_name(name, t.name), t.description or "",
                            t.input_schema, getattr(ann, "read_only_hint", None),
                            getattr(ann, "destructive_hint", None))
            if rt.is_destructive and not self.allow_destructive:
                self.hidden.append(rt)
            else:
                self.tools[rt.exposed] = rt

    def specs(self):
        return [t.spec() for t in self.tools.values()]

    async def call(self, exposed, arguments: dict) -> dict:
        """Run one tool. Always returns {'ok': bool, ...}: failures are data for the model."""
        tool = self.tools.get(exposed)
        if tool is None:
            return {"ok": False, "error": f"unknown tool '{exposed}'"}
        try:
            result = await self.clients[tool.server].call_tool(tool.name, arguments)
        except Exception as e:                             # protocol error, server crashed, ...
            return {"ok": False, "error": f"{type(e).__name__}: {e}"[:500]}
        text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        if result.is_error:
            return {"ok": False, "error": text[:2000] or "tool failed"}
        if result.structured_content is not None:
            return {"ok": True, "data": result.structured_content}
        return {"ok": True, "data": text}

    async def read_resource(self, uri):
        for client in self.clients.values():
            try:
                r = await client.read_resource(uri)
                return "\n".join(getattr(c, "text", "") for c in r.contents)
            except Exception:
                continue
        raise KeyError(uri)

    async def get_prompt(self, name, arguments):
        for client in self.clients.values():
            try:
                p = await client.get_prompt(name, arguments)
            except Exception:
                continue
            return "\n\n".join(m.content.text for m in p.messages if getattr(m.content, "text", None))
        raise KeyError(name)


# ==========================================================================
# The agent loop (Challenge 7's, async, calling tools through the hub)
# ==========================================================================

INSTRUCTIONS = """You are Desk, an autonomous assistant for Mainspring Supply, an industrial parts
distributor. Today is {today}.
Work in a loop: decide the next step, call tools, read the results, continue until the task is
completely done, then reply with a final summary and NO tool calls.
- Your abilities come ONLY from the tools you are given. Use them for every fact; never invent data.
- When several lookups don't depend on each other, request them all in the same step.
- If a tool returns an error, read it, fix your arguments or choose another approach.
- Never claim you did something (sent, changed, saved) unless a tool result confirms it.
- State any assumption you made. Final summary: what you did, results, anything you could not verify.
{server_notes}"""


@dataclass
class Limits:
    max_steps: int = 30
    token_budget: int = 600_000
    timeout_s: float = 600
    max_repeats: int = 3
    parallel: bool = True            # False = one tool call per model step


@dataclass
class Stats:
    steps: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    repeats: int = 0
    last_input: int = 0
    started: float = field(default_factory=time.perf_counter)
    trace: list = field(default_factory=list)

    @property
    def tokens(self):
        return self.tokens_in + self.tokens_out

    @property
    def elapsed(self):
        return time.perf_counter() - self.started


def stop_reason(s, lim):
    if s.steps >= lim.max_steps:
        return f"max steps reached ({lim.max_steps})"
    if s.tokens + s.last_input >= lim.token_budget:      # look ahead: next call re-sends the history
        return f"token budget: {s.tokens:,} used, next step needs ~{s.last_input:,}, budget {lim.token_budget:,}"
    if s.elapsed >= lim.timeout_s:
        return f"timeout ({s.elapsed:.0f}s of {lim.timeout_s:.0f}s)"
    if s.repeats >= lim.max_repeats:
        return f"repeated identical tool calls ({s.repeats})"
    return None


def short(text, n=110):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def gpt():
    from openai import OpenAI
    e = os.environ
    client = OpenAI(base_url=f"{e['FOUNDRY_RESOURCE_ENDPOINT'].rstrip('/')}/openai/v1/",
                    api_key=e["FOUNDRY_API_KEY"], timeout=120, max_retries=6)
    return client, e["GPT_DEPLOYMENT"]


def build_instructions(hub):
    notes = [f"\nAbout the connected servers:"] if any(hub.instructions.values()) else []
    notes += [f"- {n}: {i}" for n, i in hub.instructions.items() if i]
    return INSTRUCTIONS.format(today=date.today().isoformat(), server_notes="\n".join(notes))


async def agent_loop(task, client, model, hub, limits, history=None, verbose=True):
    tools, instructions = hub.specs(), build_instructions(hub)
    items = [*(history or []), {"role": "user", "content": task}]
    stats, seen, final, reason = Stats(), {}, None, None
    while True:
        reason = stop_reason(stats, limits)
        if reason:
            break
        response = await asyncio.to_thread(
            client.responses.create, model=model, instructions=instructions, input=items,
            tools=tools, parallel_tool_calls=limits.parallel)
        stats.steps += 1
        u = response.usage
        step_in, step_out = (u.input_tokens, u.output_tokens) if u else (0, 0)
        stats.tokens_in += step_in
        stats.tokens_out += step_out
        stats.last_input = step_in
        calls = [o for o in response.output if o.type == "function_call"]
        step = {"step": stats.steps, "tokens_in": step_in, "tokens_out": step_out,
                "total_tokens": stats.tokens, "elapsed_s": round(stats.elapsed, 1), "calls": []}
        if verbose:
            tail = f"{len(calls)} tool call(s)" if calls else "FINAL ANSWER"
            print(f"\nstep {stats.steps:>2} | model {step_in:,} in / {step_out:,} out | "
                  f"run total {stats.tokens:,} tok | {stats.elapsed:.1f}s | {tail}")
        if not calls:
            final, reason = response.output_text.strip(), "finished (model returned no tool calls)"
            stats.trace.append(step)
            break
        items += [o.model_dump(exclude_none=True) for o in response.output]

        async def one(call):
            key = (call.name, json.dumps(json.loads(call.arguments or "{}"), sort_keys=True))
            if key in seen:
                stats.repeats += 1
                return {"ok": False, "error": "You already made this exact call in this run. "
                        "Use the earlier result.", "earlier_result": seen[key]}
            try:
                args = json.loads(call.arguments or "{}")
            except json.JSONDecodeError:
                return {"ok": False, "error": "arguments were not valid JSON"}
            result = await hub.call(call.name, args)
            seen[key] = short(json.dumps(result, default=str), 300)
            return result

        results = await asyncio.gather(*(one(c) for c in calls))
        for call, result in zip(calls, results):
            payload = json.dumps(result, ensure_ascii=False, default=str)
            stats.tool_calls += 1
            stats.tool_errors += not result["ok"]
            items.append({"type": "function_call_output", "call_id": call.call_id, "output": payload})
            status = "ok" if result["ok"] else f"ERROR {short(result['error'], 60)}"
            step["calls"].append({"tool": call.name, "arguments": call.arguments,
                                  "status": status, "result_chars": len(payload)})
            if verbose:
                print(f"   {call.name:<34} {short(call.arguments, 56):<58} -> {status}, {len(payload):,} chars")
        stats.trace.append(step)

    if final is None:                                      # stopped by a limit: honest report
        if verbose:
            print(f"\nSTOPPED: {reason}. Asking the model for a progress report (no tools).")
        items.append({"role": "user", "content": f"STOP. The run was halted: {reason}. Do not call "
                      "tools. Report honestly what you completed, what you did not verify, and what remains."})
        wrap = await asyncio.to_thread(client.responses.create, model=model, instructions=instructions,
                                       input=items, tools=tools, tool_choice="none")
        if wrap.usage:
            stats.tokens_in += wrap.usage.input_tokens
            stats.tokens_out += wrap.usage.output_tokens
        final = wrap.output_text.strip()
    return final, reason, stats, items


async def run_task(task, args, hub=None):
    limits = Limits(args.max_steps, args.token_budget, args.timeout, args.max_repeats,
                    not getattr(args, "sequential", False))
    run_id = datetime.now().strftime("c8-%Y%m%d-%H%M%S")
    client, model = gpt()
    async with AsyncExitStack() as stack:
        if hub is None:
            hub = await stack.enter_async_context(McpHub(args.config, args.allow_destructive))
        print_connections(hub)
        print(f"RUN {run_id}  limits: steps={limits.max_steps} tokens={limits.token_budget:,} "
              f"timeout={limits.timeout_s:.0f}s\nTASK: {task}")
        final, reason, stats, _ = await agent_loop(task, client, model, hub, limits)
    summary = {"run_id": run_id, "task": task, "config": str(args.config), "stop_reason": reason,
               "servers": list(hub.clients), "model_steps": stats.steps, "tool_calls": stats.tool_calls,
               "tool_errors": stats.tool_errors, "tokens_in": stats.tokens_in,
               "tokens_out": stats.tokens_out, "elapsed_s": round(stats.elapsed, 1),
               "final_answer": final, "trace": stats.trace}
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    path = TRACE_DIR / f"{run_id}.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    print("\n" + "=" * 78 + f"\n{final}\n" + "=" * 78)
    print(f"stop reason : {reason}\nmodel steps : {stats.steps}   tool calls: {stats.tool_calls} "
          f"(errors {stats.tool_errors}, repeats {stats.repeats})")
    print(f"tokens      : {stats.tokens_in:,} in / {stats.tokens_out:,} out = {stats.tokens:,}")
    print(f"elapsed     : {stats.elapsed:.1f}s\ntrace       : {path}")
    return summary


def print_connections(hub):
    for name, client in hub.clients.items():
        n = sum(t.server == name for t in hub.tools.values())
        print(f"  connected  {name:<16} protocol {hub.versions[name]:<11} {n} tool(s)")
    for name, err in hub.errors.items():
        print(f"  FAILED     {name:<16} {err}")
    if hub.hidden:
        print(f"  hidden     {len(hub.hidden)} destructive tool(s) (use --allow-destructive): "
              + ", ".join(t.exposed for t in hub.hidden))


# ==========================================================================
# Small commands
# ==========================================================================

async def cmd_tools(args):
    async with McpHub(args.config, args.allow_destructive) as hub:
        print_connections(hub)
        print()
        for t in list(hub.tools.values()) + hub.hidden:
            mode = "read " if t.read_only else ("DESTR" if t.is_destructive else "write")
            hid = "  (hidden)" if t in hub.hidden else ""
            print(f"  {mode} {t.exposed:<40} {short(t.description, 60)}{hid}")
        print(f"\n{len(hub.tools)} tools exposed to the model, {len(hub.hidden)} hidden")


async def cmd_resources(args):
    async with McpHub(args.config) as hub:
        for name, client in hub.clients.items():
            try:
                res = (await client.list_resources()).resources
                tpl = (await client.list_resource_templates()).resource_templates
                prm = (await client.list_prompts()).prompts
            except Exception:
                continue                                   # server has no resources/prompts
            if res or tpl or prm:
                print(f"{name}: {len(res)} resources, {len(tpl)} templates, {len(prm)} prompts")
                for r in res:
                    print(f"   resource {r.uri}")
                for t in tpl:
                    print(f"   template {t.uri_template}")
                for p in prm:
                    print(f"   prompt   {p.name}  args={[a.name for a in (p.arguments or [])]}")


async def cmd_prompt(args):
    kv = dict(a.split("=", 1) for a in args.arguments)
    async with McpHub(args.config, args.allow_destructive) as hub:
        text = await hub.get_prompt(args.name, kv)
        print(f"--- prompt '{args.name}' from the server ---\n{text}\n")
        await run_task(text, args, hub)


def main():
    p = argparse.ArgumentParser(description="Challenge 8: the agent as an MCP client")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp):
        sp.add_argument("--config", default=str(DEFAULT_CONFIG), help="servers config file")
        sp.add_argument("--allow-destructive", action="store_true",
                        help="expose tools annotated destructive (default: hidden)")
        sp.add_argument("--max-steps", type=int, default=Limits.max_steps)
        sp.add_argument("--token-budget", type=int, default=Limits.token_budget)
        sp.add_argument("--timeout", type=float, default=Limits.timeout_s)
        sp.add_argument("--max-repeats", type=int, default=Limits.max_repeats)
        sp.add_argument("--sequential", action="store_true", help="one tool call per model step")
    r = sub.add_parser("run"); common(r); r.add_argument("task", nargs="+")
    t = sub.add_parser("tools"); common(t)
    rs = sub.add_parser("resources"); common(rs)
    pr = sub.add_parser("prompt"); common(pr); pr.add_argument("name")
    pr.add_argument("arguments", nargs="*", help="key=value")
    a = p.parse_args()
    if a.command == "run":
        asyncio.run(run_task(" ".join(a.task), a))
    else:
        asyncio.run({"tools": cmd_tools, "resources": cmd_resources, "prompt": cmd_prompt}[a.command](a))


if __name__ == "__main__":
    main()
