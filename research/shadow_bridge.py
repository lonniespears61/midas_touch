"""Explicit offline bridge; never submits broker orders."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from midas_core.stock_quotes import normalize_stock_quote
from decimal import Decimal
from shadow_recorder import ShadowRecorder, timestamp

def capture(recorder, prediction, symbol, quote, quantity, cost):
    quote = normalize_stock_quote(quote, received_at=quote['received_at'])
    if prediction["decision"] != "prediction" or prediction["direction"] != "up":
        raise ValueError("Long-stock hypothesis required")
    if symbol not in prediction["symbols"] or quote["symbol"] != symbol:
        raise ValueError("Symbol mismatch")
    if quote.get("asset_type") != "stock" or not quote.get("observation_id"):
        raise ValueError("Stock quote lineage required")
    identity = prediction["prediction_id"] + ":" + symbol
    recorder.enter(identity, symbol, prediction["story_id"] or prediction["prediction_id"],
                   prediction["input_observed_at"], prediction["predicted_at"],
                   quote["timestamp"], quote["ask"], quantity, quote["ask_size"], cost)
    return identity

def summarize(recorder):
    rows = recorder.results()
    closed = [r for r in rows if r["net"] is not None]
    nets = [Decimal(r["net"]) for r in closed]
    return {"mode":"shadow", "broker_orders":0, "closed":len(closed),
            "open":len(rows)-len(closed), "wins":sum(n>0 for n in nets),
            "losses":sum(n<0 for n in nets), "net_after_trade_costs":str(sum(nets,Decimal(0))),
            "mean_decision_latency_ms":sum(r["latency_ms"] for r in rows)/len(rows) if rows else None,
            "records":rows, "operating_costs_allocated":False}
