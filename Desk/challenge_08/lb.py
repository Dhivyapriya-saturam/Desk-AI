"""A tiny round-robin load balancer for the stretch goal.

    python lb.py --listen 8800 --backends http://127.0.0.1:8801 http://127.0.0.1:8802

Request 1 -> backend A, request 2 -> backend B, request 3 -> A, ... A backend that refuses the
connection is skipped (the request is retried on the next one). It adds an `X-Served-By` header so
you can SEE the rotation. It keeps NO per-client state: that only works because the 2026-07-28
protocol is stateless (every request carries everything the server needs). With the old
initialize-handshake + session-id design, request 2 would land on a server that never saw the
handshake and fail.
"""
import argparse
import itertools

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route

HOP = {"host", "content-length", "connection", "keep-alive", "transfer-encoding", "upgrade"}


def make_app(backends: list[str]):
    ring = itertools.cycle(range(len(backends)))
    client = httpx.AsyncClient(timeout=120)
    served = {b: 0 for b in backends}

    async def proxy(request: Request):
        body = await request.body()
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
        for _ in range(len(backends)):                     # try each backend at most once
            backend = backends[next(ring)]
            try:
                upstream = await client.send(client.build_request(
                    request.method, backend + request.url.path, params=request.query_params,
                    headers=headers, content=body), stream=True)
            except httpx.TransportError:
                continue                                    # backend down: next one
            served[backend] += 1
            out = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP | {"content-encoding"}}
            out["X-Served-By"] = backend
            return StreamingResponse(upstream.aiter_raw(), upstream.status_code, out,
                                     background=None)
        return Response("all backends are down", status_code=502)

    async def stats(request: Request):
        return Response(str(served), media_type="text/plain")

    return Starlette(routes=[Route("/_lb/stats", stats), Route("/{path:path}", proxy,
                     methods=["GET", "POST", "DELETE", "OPTIONS"])])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--listen", type=int, default=8800)
    p.add_argument("--backends", nargs="+", required=True)
    a = p.parse_args()
    uvicorn.run(make_app(a.backends), host="127.0.0.1", port=a.listen, log_level="warning")
