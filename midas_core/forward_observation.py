"""Forward SPY observation. This module has no order or fill adapter."""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path
from zoneinfo import ZoneInfo

from midas_core.adapters import jones_record
from midas_core.market_archive import cutoff

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
MINUTE = timedelta(minutes=1)
carnac = import_module("agents.04-carnac.carnac")
jones = import_module("agents.02-mr-jones.jones")
joe = import_module("agents.05-trader-joe.joe")


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Missing source clock offset")
    return dt.astimezone(timezone.utc)


def observe(stories, market, now, rules, *, provenance):
    if now.utcoffset() is None or provenance not in {"paper_sandbox", "synthetic"}:
        raise ValueError("Explicit clock and provenance required")
    now = now.astimezone(timezone.utc)
    stamp = now.isoformat()
    eligible = []
    for row in stories:
        if row.get("destination") != "Carnac" or row.get("freshness_status") != "fresh":
            continue
        seen = instant(row["observed_at"])
        clocks = [instant(t) for t in (row.get("published_at"),
                  row.get("effective_updated_at", row.get("source_updated_at"))) if t]
        if (clocks and max(clocks) <= seen <= now and seen.astimezone(ET).date() == now.astimezone(ET).date()
                and (now - max(clocks)).total_seconds() <= 3600 * float(row["freshness_window_hours"])):
            eligible.append(row)
    story = max(eligible, key=lambda r: (instant(r["observed_at"]), r["observation_id"]), default=None)
    prediction = carnac.predict({**(story or {"story_id": "no-story/" + stamp, "observation_ids": []}),
                                 "prediction_created_at": stamp}, rules)
    view, evidence = None, None
    reason = market.get("error") or "missing completed SPY bars"
    if market.get("symbol") == "SPY" and market.get("received_at"):
        received = instant(market["received_at"])
        if received > now:
            raise ValueError("Market receipt is in the future")
        bars = market["bars"]
        last = now.replace(second=0, microsecond=0) - MINUTE
        completed = {instant(b["timestamp"]): b for b in bars if instant(b["timestamp"]) + MINUTE <= received}
        wanted = [last - i * MINUTE for i in reversed(range(5))]
        if len({instant(b["timestamp"]) for b in bars}) != len(bars):
            raise ValueError("Ambiguous SPY minute")
        if all(t in completed for t in wanted):
            jones.validate_candles([completed[t] for t in wanted])
            view = jones.analyze_timeframe([completed[t] for t in wanted], 1)
            evidence = jones_record({"symbol":"SPY", "source":provenance, "timeframes":[view],
                                     "timeframe_agreement":view["trend"]})
            evidence["received_at"] = market["received_at"]
            reason = "no directional SPY forecast"
        else:
            reason = "missing or stale completed SPY bars"
    aligned = bool(view and prediction["direction"] in {"up","down"} and "SPY" in prediction["symbols"]
                   and view["trend"] == prediction["direction"])
    if view and prediction["direction"] in {"up","down"} and not aligned:
        reason = "forecast and SPY trend do not agree"
    if aligned:
        reason = "aligned hypothetical signal; entry liquidity not established"
    if type(market.get("delay_minutes")) is not int or market["delay_minutes"] != 0:
        reason = "market data unavailable, delayed or delay unverified"
    key = hashlib.sha256((provenance + "|" + stamp).encode()).hexdigest()[:20]
    decision = joe.record_decision("forward/" + key, stamp, "do_nothing", reason,
                                   "observation-v1", [prediction["prediction_id"]],
                                   [evidence["id"]] if evidence else [], "SPY")
    return {"mode":"observation_only", "provenance":provenance, "observed_at":stamp,
            "prediction":prediction, "jones":evidence, "decision":decision,
            "hypothetical_direction":prediction["direction"] if aligned else None,
            "delay_minutes":market.get("delay_minutes"), "market_error":market.get("error"),
            "order_authorized":False}


def fetch_bars():
    from webull.data.quotes.market_data import MarketData
    from midas_core.webull_paper import create_trade_client, paper_request
    api = create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET")).account_v2.client
    raw = paper_request("SPY bars", MarketData(api).get_history_bar, "SPY", "US_ETF", "M1")
    received = datetime.now(timezone.utc).isoformat()
    adapter = import_module("agents.02-mr-jones.webull_adapter")
    group = adapter.history_group(raw, "SPY")
    for row in group["result"]:
        value = row["time"]
        if isinstance(value, str) and not value.isdigit():
            instant(value)
    return {"symbol":"SPY", "received_at":received, "bars":adapter.normalize_history_response(group,"SPY"),
            "delay_minutes":group.get("delay_minutes")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True, help="Private local state directory")
    args = parser.parse_args()
    directory = args.directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    collection = subprocess.run([sys.executable, "-B", str(ROOT/"agents/01-cronkite/cronkite.py"),
                                 "--state", str(directory/"cronkite.sqlite3"), "--output", str(directory)],
                                capture_output=True, text=True, check=True, encoding="utf-8", errors="replace")
    polls = [json.loads(line) for line in collection.stdout.splitlines() if line.startswith("{")]
    stories = [json.loads(line) for line in (directory/"carnac_outbox.jsonl").read_text(encoding="utf-8").splitlines() if line]
    try:
        market = fetch_bars()
    except Exception as exc:
        market = {"error":type(exc).__name__}
    now = datetime.now(timezone.utc)
    rules = json.loads((ROOT/"agents/04-carnac/rules.json").read_text(encoding="utf-8"))
    record = observe(stories, market, now, rules, provenance="paper_sandbox")
    record["polls"] = [{k:r[k] for k in ("source","state","new") if k in r} for r in polls]
    with closing(sqlite3.connect(directory/"forward.sqlite3")) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS observations (observed_at TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("DELETE FROM observations WHERE observed_at < ?", (cutoff(now),))
        db.execute("INSERT INTO observations VALUES (?,?)", (record["observed_at"],json.dumps(record,allow_nan=False)))
    print(json.dumps({k:record[k] for k in ("mode","observed_at","hypothetical_direction","market_error","order_authorized")}))
    print(record["decision"]["reason"])


if __name__ == "__main__":
    main()
