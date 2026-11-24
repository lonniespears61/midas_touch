"""No-lookahead, market-session-aware historical replay for Midas."""
import csv
from midas_core.evaluation import direction_success
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo


def parse_timestamp(value, default_zone="America/New_York"):
    parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    if parsed.tzinfo is None:
        parsed=parsed.replace(tzinfo=ZoneInfo(default_zone))
    return parsed


def load_candles_csv(path, default_zone="America/New_York"):
    rows=[]
    with Path(path).open(newline="",encoding="utf-8") as handle:
        for source in csv.DictReader(handle):
            stamp=source.get("timestamp") or source.get("time_et")
            rows.append({
                "timestamp":parse_timestamp(stamp,default_zone).isoformat(),
                "open":float(source["open"]), "high":float(source["high"]),
                "low":float(source["low"]), "close":float(source["close"]),
                "volume":float(source["volume"]),
            })
    rows.sort(key=lambda row:parse_timestamp(row["timestamp"]))
    return rows


def split_at(candles, observed_at, lookback=1000):
    cutoff=parse_timestamp(observed_at)
    past=[row for row in candles if parse_timestamp(row["timestamp"]) <= cutoff]
    future=[row for row in candles if parse_timestamp(row["timestamp"]) > cutoff]
    return past[-lookback:],future


def _same_session_rows(candles, observed_at, market_zone="America/New_York",
                       session_open=time(9, 30), session_close=time(16, 0)):
    """Return regular-session rows from the prediction's ET trading date."""
    zone = ZoneInfo(market_zone)
    cutoff = parse_timestamp(observed_at).astimezone(zone)
    rows = []
    for row in candles:
        stamp = parse_timestamp(row["timestamp"]).astimezone(zone)
        if stamp.date() == cutoff.date() and session_open <= stamp.time() <= session_close:
            rows.append(row)
    return rows


def future_outcome(candles, observed_at, horizon_minutes):
    cutoff=parse_timestamp(observed_at)
    session = _same_session_rows(candles, observed_at)
    past=[row for row in session if parse_timestamp(row["timestamp"]) <= cutoff]
    future=[row for row in session if parse_timestamp(row["timestamp"]) > cutoff]
    if not past:
        return {"complete":False,"reason":"no_start_price"}
    # Horizons are completed market bars, not wall-clock minutes. This prevents
    # an intraday prediction from silently using an overnight/weekend gap.
    if len(future) < horizon_minutes:
        return {"complete":False,"reason":"same_session_horizon_not_available"}
    ending = future[horizon_minutes - 1]
    start=float(past[-1]["close"]); end=float(ending["close"])
    return {
        "complete":True, "horizon_minutes":horizon_minutes,
        "start_timestamp":past[-1]["timestamp"], "end_timestamp":ending["timestamp"],
        "start_price":start, "end_price":end,
        "move_percent":round((end-start)/start*100,6),
    }


def replay_prediction(prediction, candles, analyze_jones, horizons=(1,3,5,15,30,60)):
    if prediction.get("direction") in {"unclear", "no prediction"} and not prediction.get("symbols"):
        return {"prediction_id":prediction["prediction_id"], "symbol_results":{}, "jones_report":None, "outcomes":[]}
    observed_at=prediction["input_observed_at"]
    past,_=split_at(candles,observed_at)
    if not past:
        raise ValueError("prediction has no market data available before it")
    symbols = prediction.get("symbols") or []
    if not symbols:
        raise ValueError("prediction has no symbols")
    # Backward-compatible single candle stream; callers evaluating several
    # symbols must provide {symbol: candles} so no arbitrary first symbol wins.
    candle_sets = candles if isinstance(candles, dict) else {symbols[0]: candles}
    if len(symbols) > 1 and not isinstance(candles, dict):
        raise ValueError("multi-symbol predictions require candles keyed by symbol")
    results = {}
    for symbol in symbols:
        symbol_candles = candle_sets.get(symbol)
        if not symbol_candles:
            results[symbol] = {"complete": False, "reason": "symbol_data_unavailable"}
            continue
        symbol_past,_=split_at(symbol_candles,observed_at)
        if not symbol_past:
            results[symbol] = {"complete": False, "reason": "no_market_data_before_prediction"}
            continue
        report=analyze_jones({
            "symbol":symbol, "candles":symbol_past,
            "market_status":"historical replay", "source":"historical CSV",
            "warnings":["Replay uses only candles timestamped at or before the prediction input time."],
        })
        outcomes=[future_outcome(symbol_candles,observed_at,horizon) for horizon in horizons]
        for row in (x for x in outcomes if x["complete"]):
            row["direction_successful"] = direction_success(prediction, row["start_price"], row["end_price"])
        results[symbol] = {"complete": True, "jones_report": report, "outcomes": outcomes}
    first = results[symbols[0]]
    return {"prediction_id":prediction["prediction_id"], "symbol_results":results,
            "jones_report":first.get("jones_report"), "outcomes":first.get("outcomes", [])}

