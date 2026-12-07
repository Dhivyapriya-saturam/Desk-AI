"""The DONE-WHEN checks for the HTTP transport, as an executable script.

    ./servers.sh lb          (starts :8801, :8802 and the balancer on :8800)
    python verify.py [--url http://127.0.0.1:8800/mcp] [--noauth-url http://127.0.0.1:8809/mcp]

Raw HTTP is used on purpose for the auth checks: we want to see the status codes, not an SDK's
interpretation of them.
"""
import argparse
import collections
import json
import sys
import time

import httpx

from meridian_auth import READ, WRITE, mint_token

HDR = {"content-type": "application/json", "accept": "application/json, text/event-stream"}
PASS = []


def check(label, ok, detail=""):
    PASS.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {label}  {detail}")


def rpc(url, method, params=None, token=None, id_=1):
    headers = dict(HDR)
    if token:
        headers["authorization"] = f"Bearer {token}"
    # 2026-07-28 is stateless: every request is self-contained. Name the version in a header.
    # No handshake: the version and our capabilities travel inside EVERY request (params._meta),
    # and routing headers repeat the method / tool name so a proxy can route without parsing JSON.
    headers["mcp-protocol-version"] = "2026-07-28"
    headers["mcp-method"] = method
    if method == "tools/call":
        headers["mcp-name"] = (params or {}).get("name", "")
    meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "verify.py", "version": "1"}}
    body = {"jsonrpc": "2.0", "id": id_, "method": method,
            "params": {**(params or {}), "_meta": meta}}
    r = httpx.post(url, headers=headers, json=body, timeout=60)
    return r


def payload(r):
    text = r.text
    if r.headers.get("content-type", "").startswith("text/event-stream"):
        text = "".join(l[5:] for l in text.splitlines() if l.startswith("data:"))
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def call_tool(url, token, name, args):
    r = rpc(url, "tools/call", {"name": name, "arguments": args}, token)
    return r, payload(r)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8800/mcp")
    p.add_argument("--noauth-url", default=None)
    a = p.parse_args()

    print("1. authentication")
    r = rpc(a.url, "tools/list")
    check("no token                -> 401", r.status_code == 401, f"(got {r.status_code})")
    r = rpc(a.url, "tools/list", token="not.a.jwt")
    check("garbage token           -> 401", r.status_code == 401, f"(got {r.status_code})")
    r = rpc(a.url, "tools/list", token=mint_token("x", [READ], ttl_s=-10))
    check("expired token           -> 401", r.status_code == 401, f"(got {r.status_code})")
    r = rpc(a.url, "tools/list", token=mint_token("x", [WRITE]))      # signed, but no ops:read
    check("token without ops:read  -> 403", r.status_code == 403, f"(got {r.status_code})")
    r = rpc(a.url, "tools/list", token=mint_token("x", [READ]))
    check("valid read token        -> 200", r.status_code == 200, f"(got {r.status_code})")

    print("\n2. scopes per tool")
    read_tok, write_tok = mint_token("reader", [READ]), mint_token("writer", [READ, WRITE])
    r, b = call_tool(a.url, read_tok, "get_order", {"order_id": "MS-10422"})
    ok = not b.get("result", {}).get("isError", True)
    check("read token  + get_order (read tool)   allowed", ok)
    r, b = call_tool(a.url, read_tok, "draft_email", {"to": "x@y.z", "subject": "s", "body": "b"})
    res = b.get("result", {})
    check("read token  + draft_email (write tool) DENIED",
          res.get("isError") is True and "insufficient_scope" in json.dumps(res),
          f"({res.get('content', [{}])[0].get('text', '')[:80]})")
    r, b = call_tool(a.url, write_tok, "draft_email", {"to": "x@y.z", "subject": "verify", "body": "b"})
    check("write token + draft_email              allowed", not b.get("result", {}).get("isError", True))

    print("\n3. stateless + round-robin (nothing breaks across backends)")
    served = collections.Counter()
    ok = True
    for i in range(8):
        r, b = call_tool(a.url, read_tok, "check_stock", {"sku": "MS-VLV0200"}); 
        served[r.headers.get("x-served-by", "direct")] += 1
        ok &= r.status_code == 200 and not b.get("result", {}).get("isError", True)
    check("8 calls, each possibly a different server, all succeed", ok, dict(served))
    if len(served) > 1:
        check("both backends served traffic", min(served.values()) >= 3)

    if a.noauth_url:
        print("\n4. the risk (server started with --no-auth)")
        r = rpc(a.noauth_url, "tools/list")
        print(f"  INFO  unauthenticated request to the no-auth server -> {r.status_code} (anyone can call tools)")

    print(f"\n{sum(PASS)}/{len(PASS)} checks passed")
    sys.exit(0 if all(PASS) else 1)


if __name__ == "__main__":
    main()
