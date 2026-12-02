"""GLUE: exposes the ParcelPath carrier API to OUR agent as the track_shipment tool.

Everything in this file is custom code written for ONE third-party system and ONE agent.
Another agent (a teammate's IDE assistant, a Slack bot) would need its own copy.
"""
import os
import time
from datetime import datetime, timezone

import fake_carrier_api as api
from challenge_06 import GetOrderArgs, ToolError

CODES = {"PU": "picked_up", "IT": "in_transit", "OD": "out_for_delivery",
         "DL": "delivered", "EX": "exception"}

SPEC = {
    "type": "function", "name": "track_shipment", "strict": True,
    "description": (
        "Get live carrier tracking events for a SHIPPED order from the carrier's own system. "
        "Returns carrier, latest status (picked_up | in_transit | out_for_delivery | delivered | "
        "exception) with location and detail, plus the full event history. Use it to find out "
        "why a shipped order has not arrived. Orders that never shipped return 'not_found'."),
    "parameters": {
        "type": "object", "additionalProperties": False, "required": ["order_id"],
        "properties": {"order_id": {"type": "string", "description": "e.g. 'MS-10323'"}},
    },
}


class TrackShipmentArgs(GetOrderArgs):
    """Same order-id validation as get_order."""


def track_shipment(args: TrackShipmentArgs):
    headers = {"X-PP-Key": os.getenv("PARCELPATH_API_KEY", "demo-key")}
    for _attempt in range(3):                                  # their rate limiter
        status, body = api.request("GET", "/v2/track", headers, {"ref": args.order_id})
        if status != 429:
            break
        time.sleep(body.get("retry_after_ms", 200) / 1000)
    if status == 401:
        raise ToolError("auth_error", "Carrier API rejected our credentials.")
    if status == 404:
        raise ToolError("not_found", f"The carrier has no shipment for {args.order_id} "
                                     "(it may not have shipped yet).", order_id=args.order_id)
    if status == 429:
        raise ToolError("rate_limited", "Carrier API is rate limiting us; try again shortly.")
    if status != 200:
        raise ToolError("upstream_error", f"Carrier API returned HTTP {status}.")
    events = [{
        "time": datetime.fromtimestamp(e["t"] / 1000, timezone.utc).isoformat(timespec="minutes"),
        "status": CODES.get(e["c"], e["c"]),
        "location": e["l"].title(),
        "detail": e.get("m", "").capitalize() or None,
    } for e in body["evts"]]
    return {"order_id": args.order_id, "carrier": body["svc"], "latest": events[-1], "events": events}
