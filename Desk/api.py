"""HTTP wrapper around the Challenge 9 agent, for deployment (Azure Container Apps).

    uvicorn api:app --host 0.0.0.0 --port 8000      (run from the Desk folder)

Endpoints
    GET  /health                 liveness probe, no auth
    POST /run   {"task": "..."}  run the Challenge 9 agent once, returns the final answer + usage
    GET  /tools?query=...        what search_tools would return for a query (no model call)

Every endpoint except /health requires the header  X-API-Key: <DESK_API_KEY>.
The agent spends model tokens and can call MCP tools, so it must not be open to the internet.
Destructive tools stay hidden (allow_destructive is always False here).
"""
import argparse
import asyncio
import hmac
import os
import shutil

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import challenge_09 as c9

CONFIG = os.getenv("DESK_MCP_CONFIG", str(c9.HERE / "mcp_servers_cloud.json"))
API_KEY = os.getenv("DESK_API_KEY", "")

app = FastAPI(title="Desk agent (Challenge 9)")
# Qdrant local mode and the memory SQLite file are single-writer: run one agent at a time.
_run_lock = asyncio.Lock()


def require_key(x_api_key: str = Header(default="")):
    if not API_KEY:
        raise HTTPException(503, "Server is missing DESK_API_KEY")
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(401, "Invalid or missing X-API-Key")


class RunRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)
    max_steps: int = Field(default=40, ge=1, le=60)
    run_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    include_trace: bool = False


def run_args(req: RunRequest) -> argparse.Namespace:
    """Same defaults as `challenge_09.py run`."""
    return argparse.Namespace(
        config=CONFIG, allow_destructive=False, max_steps=req.max_steps, token_budget=1_500_000,
        timeout=900, max_repeats=4, sequential=False, run_id=req.run_id,
        compact_at=c9.COMPACT_AT, keep_steps=c9.KEEP_STEPS, stale_steps=c9.STALE_STEPS,
        max_inline=c9.MAX_INLINE_CHARS, all_tools=False)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/run", dependencies=[Depends(require_key)])
async def run(req: RunRequest):
    if _run_lock.locked():
        raise HTTPException(429, "Another run is in progress, try again shortly")
    async with _run_lock:
        try:
            summary, *_ = await c9.run_task(req.task, run_args(req), quiet=True)
        except Exception as e:
            raise HTTPException(500, f"{type(e).__name__}: {e}"[:500]) from e
    if not req.include_trace:
        summary.pop("trace", None)
    return summary


@app.get("/tools", dependencies=[Depends(require_key)])
async def tools(query: str = ""):
    if _run_lock.locked():
        raise HTTPException(429, "A run is in progress, try again shortly")
    async with _run_lock, c9.c8.McpHub(CONFIG) as hub:
        result = {"servers": {n: "connected" for n in hub.clients} | hub.errors,
                  "tool_count": len(hub.tools)}
        if query:
            ctx = c9.Context(hub, "api-tools-probe", on_demand=True)
            res = ctx.search_tools(query)["data"]
            result["matches"] = [x["name"] for x in res.get("loaded", [])]
            shutil.rmtree(ctx.dir, ignore_errors=True)
    return result
