"""Ben's fixed-horizon forward diagnostic; never authorizes orders."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from importlib import import_module

ben = import_module("agents.12-ben.ben")
HORIZON = timedelta(minutes=15)
MAX_AGE = timedelta(seconds=60)

def _time(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Explicit timestamp offset required")
    return dt.astimezone(timezone.utc)

def _mid(quote, boundary, provenance):
    if (quote.get("symbol") != "SPY" or quote.get("provenance") != provenance
            or type(quote.get("delay_minutes")) is not int or quote["delay_minutes"] != 0
            or quote.get("freshness_verified") is not True):
        raise ValueError("Unverified quote")
    observed = _time(quote["observed_at"])
    received = _time(quote["received_at"])
    if not boundary - MAX_AGE <= observed <= received <= boundary:
        raise ValueError("Stale or future quote")
    bid, ask = Decimal(str(quote["bid"])), Decimal(str(quote["ask"]))
    if not bid.is_finite() or not ask.is_finite() or not 0 < bid <= ask:
        raise ValueError("Invalid quote")
    if not isinstance(quote.get("id"), str) or not quote["id"].strip():
        raise ValueError("Missing quote lineage")
    return (bid + ask) / 2

def grade(prediction, start_quote, end_quote, *, as_of, provenance):
    """Grade a separately labelled 15-minute diagnostic, not Carnac's broad horizon.

    Quotes must be independently verified, received by their respective boundaries,
    and persisted with source IDs. Caller supplies the original frozen prediction.
    """
    if provenance not in {"paper_sandbox", "synthetic"}:
        raise ValueError("Unsupported provenance")
    start = _time(prediction["predicted_at"])
    end = start + HORIZON
    now = _time(as_of)
    if now < start:
        raise ValueError("Prediction is in the future")
    result = {"prediction_id": prediction["prediction_id"],
              "predicted_at": start.isoformat(), "due_at": end.isoformat(),
              "rules_version": prediction["rules_version"], "provenance": provenance,
              "diagnostic": "SPY_midpoint_15m", "original_horizon": prediction.get("horizon"),
              "direction_outcome": "pending", "observed_move_percent": None,
              "quote_ids": [], "pending_reason": None}
    if prediction["decision"] != "prediction":
        result["direction_outcome"] = "no prediction"
        return result
    if "SPY" not in prediction.get("symbols", []):
        result["direction_outcome"] = "not applicable"
        return result
    if prediction["direction"] not in {"up", "down", "hold steady"}:
        raise ValueError("Invalid direction")
    if now < end:
        result["pending_reason"] = "horizon incomplete"
        return result
    try:
        a = _mid(start_quote or {}, start, provenance)
        b = _mid(end_quote or {}, end, provenance)
        if start_quote["id"] == end_quote["id"]:
            raise ValueError("Repeated quote")
    except (ValueError, TypeError, KeyError, InvalidOperation, AttributeError):
        result["pending_reason"] = "missing or unverified boundary prices"
        return result
    scored = ben.score_prediction({"carnac": prediction, "market_outcome": {
        "horizon_complete": True, "start_price": str(a), "end_price": str(b)}})
    for key in ("direction_outcome", "observed_move_percent", "pending_reason"):
        if key in scored:
            result[key] = scored[key]
    result["quote_ids"] = [start_quote["id"], end_quote["id"]]
    return result
