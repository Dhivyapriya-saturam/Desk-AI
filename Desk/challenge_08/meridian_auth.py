"""Authentication for the HTTP transport of meridian-ops.

A token is a signed JWT (HS256). The server only has to check the signature, the expiry and the
audience, then read the `scope` claim:

    ops:read    may call read-only tools (get_order, find_orders, ...) and read resources
    ops:write   may call tools that change something (draft_email)

The signing secret comes from the MERIDIAN_JWT_SECRET env var, or from Desk/challenge_08/.jwt_secret
(created on first use, 0600, git-ignored). This is a teaching-sized issuer; production would use a
real OAuth authorization server and only keep the *verifier* half of this file.
"""
import os
import secrets
import time
from pathlib import Path

import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken

HERE = Path(__file__).resolve().parent
SECRET_FILE = HERE / ".jwt_secret"
AUDIENCE = "meridian-ops"
ISSUER = "meridian-local-issuer"
READ, WRITE = "ops:read", "ops:write"


def secret() -> str:
    if os.getenv("MERIDIAN_JWT_SECRET"):
        return os.environ["MERIDIAN_JWT_SECRET"]
    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(secrets.token_hex(32))
        SECRET_FILE.chmod(0o600)
    return SECRET_FILE.read_text().strip()


def mint_token(subject: str, scopes: list[str], ttl_s: int = 3600) -> str:
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": subject, "scope": " ".join(scopes),
                       "iat": now, "exp": now + ttl_s}, secret(), algorithm="HS256")


class JWTVerifier:
    """Plugged into MCPServer(token_verifier=...): turns 'Bearer <jwt>' into an AccessToken.
    Returning None makes the SDK answer HTTP 401 before any MCP code runs."""

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = jwt.decode(token, secret(), algorithms=["HS256"], audience=AUDIENCE,
                                issuer=ISSUER, options={"require": ["exp", "sub", "aud"]})
        except jwt.PyJWTError:
            return None
        return AccessToken(token=token, client_id=claims["sub"], subject=claims["sub"],
                           scopes=str(claims.get("scope", "")).split(), expires_at=claims["exp"],
                           resource=AUDIENCE)


class InsufficientScope(Exception):
    pass


def require_scope(scope: str, http: bool) -> str:
    """Called at the top of every tool. Returns who is calling.
    stdio has no token: the process is launched by the user, so it is trusted (http=False).
    On HTTP the token's scopes must contain `scope`."""
    if not http:
        return "local-stdio"
    token = get_access_token()
    if token is None:                       # cannot happen behind the auth middleware; fail closed
        raise InsufficientScope("authentication required")
    if scope not in token.scopes:
        raise InsufficientScope(
            f"insufficient_scope: this tool needs '{scope}', your token has {token.scopes or 'none'}")
    return token.subject or token.client_id
