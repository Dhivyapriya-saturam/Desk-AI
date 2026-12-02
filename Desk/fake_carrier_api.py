"""A PRETEND third-party carrier tracking API ("ParcelPath"), standing in for UPS/FedEx/XPO.

This is NOT our code in the story: it has its own auth header, URL scheme, field names,
millisecond timestamps, two-letter status codes and rate limiting. That is exactly what
integration glue has to translate. Treat it as a black box reached over HTTP.
"""
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

_DB = Path(__file__).resolve().parents[1] / "seed" / "orders.db"
_VALID_KEY = "demo-key"
_calls = 0


def _carrier_records():
    """The carrier's own shipment records (seeded from our orders so the demo is consistent)."""
    conn = sqlite3.connect(f"file:{_DB}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT id, carrier, ship_date, delivery_date FROM orders WHERE ship_date IS NOT NULL").fetchall()
    conn.close()
    return {r[0]: {"carrier": r[1], "ship": r[2], "delivered": r[3]} for r in rows}


def _ms(day: date, hour: int) -> int:
    return int(datetime.combine(day, time(hour), tzinfo=timezone.utc).timestamp() * 1000)


def _events(rec):
    ship = date.fromisoformat(rec["ship"])
    events = [{"t": _ms(ship, 15), "c": "PU", "l": "MEMPHIS TN"},
              {"t": _ms(ship + timedelta(days=1), 3), "c": "IT", "l": "LOUISVILLE KY"}]
    if rec["delivered"]:
        events.append({"t": _ms(date.fromisoformat(rec["delivered"]), 14), "c": "DL", "l": "DESTINATION"})
    elif (date.today() - ship).days > 14:
        events.append({"t": _ms(ship + timedelta(days=4), 9), "c": "EX", "l": "INDIANAPOLIS IN",
                       "m": "HELD AT TERMINAL - CONSIGNEE ADDRESS UNVERIFIED"})
    else:
        events.append({"t": _ms(ship + timedelta(days=2), 8), "c": "OD", "l": "LOCAL HUB"})
    return events


def request(method: str, path: str, headers: dict | None = None, params: dict | None = None):
    """Simulated HTTP call. Returns (status_code, json_body)."""
    global _calls
    _calls += 1
    if (headers or {}).get("X-PP-Key") != _VALID_KEY:
        return 401, {"err": "AUTH", "msg": "missing or invalid X-PP-Key"}
    if _calls % 5 == 0:                                   # every 5th call is rate limited
        return 429, {"err": "RATE", "retry_after_ms": 200}
    if method != "GET" or path != "/v2/track":
        return 404, {"err": "ROUTE"}
    ref = (params or {}).get("ref")
    rec = _carrier_records().get(ref)
    if rec is None:
        return 404, {"err": "NOREF", "msg": f"no shipment for reference {ref}"}
    return 200, {"ref": ref, "svc": rec["carrier"], "evts": _events(rec)}
