"""No-lookahead historical prediction replay for Midas."""
import csv
from datetime import datetime, timedelta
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


def future_outcome(candles, observed_at, horizon_minutes):
    cutoff=parse_timestamp(observed_at)
    past,future=split_at(candles,observed_at)
    if not past:
        return {"complete":False,"reason":"no_start_price"}
    target=cutoff+timedelta(minutes=horizon_minutes)
    eligible=[row for row in future if parse_timestamp(row["timestamp"]) >= target]
    if not eligible:
        return {"complete":False,"reason":"horizon_not_available"}
    start=float(past[-1]["close"]); end=float(eligible[0]["close"])
    return {
        "complete":True, "horizon_minutes":horizon_minutes,
        "start_timestamp":past[-1]["timestamp"], "end_timestamp":eligible[0]["timestamp"],
        "start_price":start, "end_price":end,
        "move_percent":round((end-start)/start*100,6),
    }


def replay_prediction(prediction, candles, analyze_jones, horizons=(1,3,5,15,30,60)):
    observed_at=prediction["input_observed_at"]
    past,_=split_at(candles,observed_at)
    if not past:
        raise ValueError("prediction has no market data available before it")
    report=analyze_jones({
        "symbol":prediction["symbols"][0],
        "candles":past,
        "market_status":"historical replay",
        "source":"historical CSV",
        "warnings":["Replay uses only candles timestamped at or before the prediction input time."],
    })
    outcomes=[future_outcome(candles,observed_at,horizon) for horizon in horizons]
    completed=[row for row in outcomes if row["complete"]]
    direction=prediction.get("direction")
    for row in completed:
        move=row["move_percent"]
        row["direction_successful"]=(direction=="up" and move>0) or (direction=="down" and move<0)
    return {"prediction_id":prediction["prediction_id"],"jones_report":report,"outcomes":outcomes}

