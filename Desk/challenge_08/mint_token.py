"""Print a bearer token for the HTTP server.

    python mint_token.py read                 -> token with ops:read
    python mint_token.py write                -> token with ops:read ops:write
    python mint_token.py read --ttl 5         -> expires in 5 seconds (to test expiry)
"""
import argparse

from meridian_auth import READ, WRITE, mint_token

p = argparse.ArgumentParser()
p.add_argument("level", choices=["read", "write"])
p.add_argument("--sub", default="desk-agent")
p.add_argument("--ttl", type=int, default=3600)
a = p.parse_args()
print(mint_token(a.sub, [READ] if a.level == "read" else [READ, WRITE], a.ttl))
