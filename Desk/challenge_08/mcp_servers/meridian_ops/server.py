"""meridian-ops: the Mainspring Supply tools, behind the Model Context Protocol.

    python server.py                                  stdio  (a client launches it as a subprocess)
    python server.py --http --port 8801               Streamable HTTP, bearer-token auth, scopes
    python server.py --http --port 8801 --no-auth     HTTP without auth (ONLY to demonstrate the risk)

What it exposes
    tools      get_order, find_orders, search_catalog, check_stock, calculate, track_shipment,
               search_policies            -> read-only, need scope ops:read
               draft_email                -> writes a file, needs scope ops:write
    resources  policy://<file>            -> the 12 policy documents (also a policy://{name} template)
    prompt     delay-apology              -> a reusable instruction for apologising for a late order

The business logic is the SAME code the Challenge 6/7 agent had hard-wired. It now lives only here;
the agent (challenge_08.py) knows nothing about orders or catalogs.
"""
import argparse
import atexit
import json
import shutil
import sys
import tempfile
import threading
from datetime import datetime
from typing import Any
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESK = HERE.parents[2]                       # .../Desk
sys.path[:0] = [str(DESK), str(HERE.parent.parent)]     # business code + meridian_auth

from mcp.server import MCPServer                                   # noqa: E402
from mcp.server.auth.settings import AuthSettings                  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError as McpToolError   # noqa: E402
from mcp.types import ToolAnnotations                              # noqa: E402
from pydantic import ValidationError                               # noqa: E402

import carrier_glue                                                # noqa: E402
import challenge_06 as c6                                          # noqa: E402
import challenge_07 as c7                                          # noqa: E402
import meridian_auth as auth                                       # noqa: E402

POLICY_DIR = DESK.parent / "seed" / "policies"
HTTP = {"on": False}                    # set in main(); decides whether scopes are enforced
c7.RUN["id"] = datetime.now().strftime("mcp-%Y%m%d-%H%M%S")      # outbox folder for drafts

# Tool descriptions are the ones already written (and tuned) for Challenge 6/7.
DESC = {t["name"]: t["description"] for t in c6.TOOLS + c7.NEW_TOOLS}

mcp = MCPServer(
    "meridian-ops",
    title="Meridian Ops",
    version="1.0.0",
    instructions=("Mainspring Supply operations: orders, product catalog, stock, shipment tracking, "
                  "policy search, and email drafts (drafts are saved for review, never sent)."),
    # HTTP only: the verifier + AuthSettings are attached in build_http_app(), see below.
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                            open_world_hint=False)
READ_ONLY_OPEN = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                                 open_world_hint=True)       # talks to a 3rd-party system
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                        open_world_hint=False)               # creates a file; overwrites nothing


def call(scope, fn, model, **kwargs):
    """Scope check -> validate arguments -> run -> turn failures into MCP tool errors."""
    try:
        auth.require_scope(scope, HTTP["on"])
        return fn(model.model_validate(kwargs))
    except auth.InsufficientScope as e:
        raise McpToolError(str(e)) from None
    except ValidationError as e:
        raise McpToolError("invalid_arguments: " + "; ".join(
            f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())) from None
    except c6.ToolError as e:
        raise McpToolError(json.dumps({"error": e.kind, "message": str(e), **e.details})) from None


# ---------------------------------------------------------------- read tools (ops:read)

@mcp.tool(description=DESC["get_order"], annotations=READ_ONLY)
def get_order(order_id: str) -> dict[str, Any]:
    return call(auth.READ, c6.get_order, c6.GetOrderArgs, order_id=order_id)


@mcp.tool(description=DESC["find_orders"], annotations=READ_ONLY)
def find_orders(customer: str | None = None, statuses: list[str] | None = None,
                min_days_since_order: int | None = None, limit: int | None = None) -> dict[str, Any]:
    return call(auth.READ, c7.find_orders, c7.FindOrdersArgs, customer=customer, statuses=statuses,
                min_days_since_order=min_days_since_order, limit=limit)


@mcp.tool(description=DESC["search_catalog"], annotations=READ_ONLY)
def search_catalog(query: str, category: str | None = None, max_price: float | None = None,
                   in_stock_only: bool | None = None, hazmat: bool | None = None,
                   limit: int | None = None) -> dict[str, Any]:
    filters = {k: v for k, v in dict(category=category, max_price=max_price,
                                     in_stock_only=in_stock_only, hazmat=hazmat).items()
               if v is not None}
    return call(auth.READ, c6.search_catalog, c6.SearchCatalogArgs, query=query,
                filters=filters or None, limit=limit)


@mcp.tool(description=DESC["check_stock"], annotations=READ_ONLY)
def check_stock(sku: str) -> dict[str, Any]:
    return call(auth.READ, c6.check_stock, c6.CheckStockArgs, sku=sku)


@mcp.tool(description=DESC["calculate"], annotations=READ_ONLY)
def calculate(expression: str) -> dict[str, Any]:
    return call(auth.READ, c6.calculate, c6.CalculateArgs, expression=expression)


@mcp.tool(description=carrier_glue.SPEC["description"], annotations=READ_ONLY_OPEN)
def track_shipment(order_id: str) -> dict[str, Any]:
    return call(auth.READ, carrier_glue.track_shipment, carrier_glue.TrackShipmentArgs,
                order_id=order_id)


# The policy index is an embedded Qdrant database, which allows ONE open handle per folder, and
# the SDK runs sync tools in parallel threads. Two consequences, both found the hard way:
#   * parallel search_policies calls raced to open the folder     -> one lock around the search
#   * two server instances (load-balancer stretch) fought over it -> each process searches its
#     own private copy of the (read-only) index
_policy_lock = threading.Lock()
_policy_ready = {"done": False}


def _private_index_copy():
    import challenge_05 as rag
    tmp = Path(tempfile.mkdtemp(prefix="meridian-index-"))
    shutil.copytree(rag.DB_DIR, tmp / "db")
    rag.DB_DIR = tmp / "db"
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)


@mcp.tool(description=DESC["search_policies"], annotations=READ_ONLY)
def search_policies(query: str) -> dict[str, Any]:
    def locked_search(args):
        with _policy_lock:
            if not _policy_ready["done"]:
                _private_index_copy()
                _policy_ready["done"] = True
            return c6.search_policies(args)
    return call(auth.READ, locked_search, c6.SearchPoliciesArgs, query=query)


# ---------------------------------------------------------------- write tool (ops:write)

@mcp.tool(description=DESC["draft_email"], annotations=WRITE)
def draft_email(to: str, subject: str, body: str) -> dict[str, Any]:
    return call(auth.WRITE, c7.draft_email, c7.DraftEmailArgs, to=to, subject=subject, body=body)


# ---------------------------------------------------------------- resources: the policy documents

def _reader(text):
    def read() -> str:
        return text
    return read


def _register_policies():
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("#")), path.stem)

        mcp.resource(f"policy://{path.stem}", name=path.stem, title=title, mime_type="text/markdown",
                     description=f"Mainspring policy document: {title}")(_reader(text))


_register_policies()


@mcp.resource("policy://by-file/{name}", mime_type="text/markdown",
              description="Any policy document by file stem, e.g. 09-backorders")
def policy_by_name(name: str) -> str:
    path = POLICY_DIR / f"{Path(name).name}.md"            # Path(name).name blocks ../ traversal
    if not path.is_file():
        raise ValueError(f"No policy named {name!r}")
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the prompt

@mcp.prompt(name="delay-apology", title="Delay apology",
            description="Apologise to a customer for a late order, using real order data and policy.")
def delay_apology(order_id: str, tone: str = "warm and professional") -> str:
    return (
        f"Write a delay-apology email for order {order_id}. Tone: {tone}.\n"
        f"1. Call get_order for {order_id}; if it has shipped, call track_shipment too.\n"
        "2. Call check_stock for each backordered line item.\n"
        "3. Call search_policies for the backorder / shipping rules that apply and cite them.\n"
        "4. Call draft_email with the finished email (sign off as 'Mainspring Supply Customer "
        "Service'). Only state facts the tools returned. Do not promise dates you cannot verify."
    )


# ---------------------------------------------------------------- run it

def build_http_app(authenticate: bool):
    """The HTTP app. Auth needs the verifier at construction time, so we rebuild the server's
    auth settings here instead of in MCPServer(...)."""
    if authenticate:
        mcp.settings.auth = AuthSettings(
            issuer_url="http://localhost/issuer", resource_server_url="http://localhost/mcp",
            required_scopes=[auth.READ], validate_token_resource=False)  # every request needs at least ops:read
        mcp._token_verifier = auth.JWTVerifier()
    return mcp.streamable_http_app(stateless_http=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--http", action="store_true")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8801)
    p.add_argument("--no-auth", action="store_true", help="HTTP without auth (demo of the risk)")
    a = p.parse_args()
    if not a.http:
        mcp.run("stdio")                       # stdout is the protocol channel: never print to it
        return
    import uvicorn
    HTTP["on"] = not a.no_auth
    app = build_http_app(not a.no_auth)
    print(f"meridian-ops on http://{a.host}:{a.port}/mcp  auth={'ON' if HTTP['on'] else 'OFF'}",
          file=sys.stderr)
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
