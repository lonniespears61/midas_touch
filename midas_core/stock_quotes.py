"""Read-only normalization of existing stock quote events; no API requests."""
from datetime import datetime, timezone
from decimal import Decimal

def normalize_stock_quote(event, *, received_at):
    def stamp(value):
        t = datetime.fromisoformat(value)
        if t.utcoffset() is None:
            raise ValueError("Timezone required")
        return t.astimezone(timezone.utc)
    t = stamp(event["timestamp"])
    now = stamp(received_at)
    if event.get("asset_type") != "stock" or event.get("delayed") is not False:
        raise ValueError("Verified real-time stock quote required")
    if not 0 <= (now-t).total_seconds() <= 1:
        raise ValueError("Stale or future quote")
    if not event.get("symbol") or not event.get("observation_id"):
        raise ValueError("Quote identity required")
    bid, ask = (Decimal(str(event[k])) for k in ("bid","ask"))
    if not bid.is_finite() or not ask.is_finite() or not 0 < bid <= ask:
        raise ValueError("Invalid bid/ask")
    for k in ("bid_size","ask_size"):
        if type(event[k]) is not int or event[k] <= 0:
            raise ValueError("Positive displayed share size required")
    return {**event, "timestamp":t.isoformat(), "bid":str(bid), "ask":str(ask),
            "received_at":now.isoformat(), "age_seconds":(now-t).total_seconds()}
