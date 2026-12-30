"""Bounded historical stock-data capture; no order, live collection or scheduling path.

The source manifest identifies the historical stock universe, not the winners.
Fetch price/volume from the existing provider and write the current Store schema.
Historical quotes and public float are not inferred from bars or present-day data.
"""
import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

from midas_core.collector_service import Store, Budget, Provider, batches, event_time, utcnow
from midas_core.recovery_lock import exclusive_operation
from midas_core.session_calendar import ET, session_hours
from midas_core.webull_evidence import valid_symbol, stamp

SESSIONS = ("PRE", "RTH", "ATH", "OVN")
STATE = "stock_history_backfill_v1:"
MAX_BATCHES = 4


@dataclass(frozen=True)
class Window:
    day: date
    phase: str
    start: datetime
    end: datetime


def previous_session(day):
    day -= timedelta(days=1)
    while session_hours(day) is None:
        day -= timedelta(days=1)
    return day


def trading_days(end, count):
    if type(count) is not int or not 1 <= count <= 30 or session_hours(end) is None:
        raise ValueError("Use 1–30 trading days ending on a regular exchange session")
    days = [end]
    while len(days) < count:
        days.append(previous_session(days[-1]))
    return tuple(reversed(days))


def windows(day):
    previous = previous_session(day)
    close = session_hours(previous)[1]
    regular_end = session_hours(day)[1]
    # Capture the minute ending at the previous official close, prior after-hours,
    # then the evening before the target session through its actual closing bell.
    # Weekend/holiday non-session calendar hours are not silently treated as trades.
    return (
        Window(day, "prior_close_afterhours", close - timedelta(minutes=1),
               datetime.combine(previous, time(20), ET)),
        Window(day, "overnight_premarket_regular",
               datetime.combine(day - timedelta(days=1), time(20), ET), regular_end),
    )


def load_plan(path, days):
    """Accept either a common authorized universe or dated candidate lists.

    A candidate-only source must stay labeled as such. No claim of market-wide
    ranking completeness or low-float eligibility is made by this utility.
    """
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict) or not isinstance(raw.get("source"), str) or not raw["source"].strip():
        raise ValueError("Local universe source required")
    if ("symbols" in raw) == ("by_date" in raw):
        raise ValueError("Supply exactly one of symbols or by_date")
    if "by_date" in raw:
        if not isinstance(raw["by_date"], dict) or set(raw["by_date"]) != {d.isoformat() for d in days}:
            raise ValueError("Explicit dated universe required for every requested session")
    universe = {}
    for day in days:
        symbols = raw["symbols"] if "symbols" in raw else raw["by_date"][day.isoformat()]
        if not isinstance(symbols, list) or any(not valid_symbol(s, "US_STOCK") for s in symbols):
            raise ValueError("Invalid stock universe")
        if len(set(symbols)) != len(symbols):
            raise ValueError("Duplicate stock in universe")
        universe[day] = tuple(sorted(symbols))
    digest = hashlib.sha256(json.dumps(
        {"source":raw["source"], "by_date":{d.isoformat():list(s) for d,s in universe.items()}},
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return digest, universe


def jobs(universe):
    for day, symbols in sorted(universe.items()):
        for window in windows(day):
            for batch in batches(symbols):
                key = hashlib.sha256(json.dumps(
                    [day.isoformat(), window.phase, batch], separators=(",", ":")).encode()).hexdigest()
                yield key, window, batch


def ms(dt):
    return int(dt.timestamp()*1000)


def normalize_group(group, window, received):
    """Validate the entire response before writing any bars for that symbol."""
    if not isinstance(group.get("result"), list):
        raise ValueError("Missing historical bar array")
    seen = set()
    zero_volume = session_code_missing = 0
    for row in group["result"]:
        t = event_time(row["time"])
        if not window.start <= t < window.end or t.second or t.microsecond or t + timedelta(minutes=1) > received:
            raise ValueError("Unexpected or incomplete historical bar clock")
        if t in seen:
            raise ValueError("Duplicate historical bar")
        seen.add(t)
        o,h,l,c,v = (Decimal(str(row[k])) for k in ("open","high","low","close","volume"))
        if not all(x.is_finite() for x in (o,h,l,c,v)) or not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0:
            raise ValueError("Invalid historical OHLCV")
        zero_volume += v == 0
        session_code_missing += row.get("trading_sessions") in (None, "", [])
    return len(seen), zero_volume, session_code_missing


def capture_batch(store, provider, window, batch, clock=utcnow):
    # Each interval contains at most 1,200 possible one-minute bars, including
    # DST/early-close semantics via actual zoned windows.
    minutes = int((window.end.astimezone(timezone.utc)-window.start.astimezone(timezone.utc)).total_seconds()/60)
    if not 1 <= minutes <= 1200 or window.end > clock():
        raise ValueError("Historical window out of bounds")
    raw = provider.call("stock history backfill", provider.market.get_batch_history_bar,
        list(batch), "US_STOCK", "M1", count=str(minutes),
        trading_sessions=list(SESSIONS), start_time=ms(window.start), end_time=ms(window.end)-1)
    received = clock()
    groups = raw.get("result") if isinstance(raw, dict) else raw
    if not isinstance(groups, list):
        raise ValueError("Unexpected history envelope")
    found = {}
    for group in groups:
        if not isinstance(group, dict) or group.get("symbol") not in batch or group["symbol"] in found:
            raise ValueError("Unexpected or duplicate response symbol")
        found[group["symbol"]] = group
    stats = {"requested_symbols":len(batch), "returned_symbols":len(found),
             "missing_symbols":len(batch)-len(found), "empty_symbols":0,
             "invalid_symbols":0, "bars":0, "zero_volume_bars":0,
             "missing_session_code_bars":0, "missing_delay_symbols":0}
    # Check each group before calling the existing Store.history validator.
    for symbol, group in found.items():
        try:
            n, zero, missing_code = normalize_group(group, window, received)
        except (KeyError, TypeError, ValueError, ArithmeticError, OverflowError):
            stats["invalid_symbols"] += 1
            continue
        if n == 0:
            stats["empty_symbols"] += 1
            continue
        stored = store.history("US_STOCK", group, received)
        if stored != n:
            stats["invalid_symbols"] += 1
        stats["bars"] += stored
        stats["zero_volume_bars"] += zero
        stats["missing_session_code_bars"] += missing_code
        stats["missing_delay_symbols"] += group.get("delay_minutes") is None
    stats["status"] = ("partial" if any(stats[k] for k in (
        "missing_symbols","empty_symbols","invalid_symbols","missing_session_code_bars","missing_delay_symbols"))
        else "captured")
    return stats


def pending_jobs(store, digest, universe, retry_partial=False):
    for key, window, batch in jobs(universe):
        prior = store.get(STATE+digest+":"+key)
        if prior is None or (retry_partial and prior["status"] == "partial"):
            yield key, window, batch


def report(store, digest, universe):
    daily = {d.isoformat():{"requested_universe_symbols":len(symbols),
             "planned_batches":0,"attempted_batches":0,"captured_batches":0,"partial_batches":0,
             "bars_returned":0,"missing_symbols":0,"empty_symbols":0,
             "invalid_symbols":0,"zero_volume_bars":0,"missing_session_code_bars":0,
             "missing_delay_symbols":0, "unique_canonical_bars":0,
             "prior_close_bar_symbols":0,"cutoff_0259_bar_symbols":0} for d,symbols in universe.items()}
    covered = {d.isoformat():set() for d in universe}
    for key, window, batch in jobs(universe):
        day = window.day.isoformat()
        row = daily[day]
        placeholders = ",".join("?" for _ in batch)
        # Read canonical rows, rather than mistaking repeated responses for new data.
        for symbol,n in store.db.execute(
            f"SELECT symbol,count(*) FROM market_bars WHERE category='US_STOCK' "
            f"AND symbol IN ({placeholders}) AND event_at>=? AND event_at<? GROUP BY symbol",
            (*batch,stamp(window.start),stamp(window.end))):
            covered[day].add(symbol)
            row["unique_canonical_bars"]+=n
        boundary = (window.start if window.phase=="prior_close_afterhours" else
            datetime.combine(window.day,time(2,59),ET))
        count = store.db.execute(
            f"SELECT count(*) FROM market_bars WHERE category='US_STOCK' "
            f"AND symbol IN ({placeholders}) AND event_at=?",
            (*batch,stamp(boundary))).fetchone()[0]
        row["prior_close_bar_symbols" if window.phase=="prior_close_afterhours"
            else "cutoff_0259_bar_symbols"]+=count
        row["planned_batches"] += 1
        item = store.get(STATE+digest+":"+key)
        if item is None:
            continue
        row["attempted_batches"] += 1
        row[item["status"]+"_batches"] += 1
        row["bars_returned"] += item["bars"]
        for field in ("missing_symbols","empty_symbols","invalid_symbols","zero_volume_bars",
                      "missing_session_code_bars","missing_delay_symbols"):
            row[field] += item[field]
    for day,row in daily.items():
        row["symbols_with_canonical_bars"]=len(covered[day])
        row["pending_batches"] = row["planned_batches"]-row["attempted_batches"]
        row["coverage_verified"] = False
    return {"status":"aggregate_progress", "manifest_sha256":digest,
        "days":daily, "historical_float":"not_supplied_by_bar_endpoint",
        "historical_quotes":"not_supplied_by_bar_endpoint",
        "ranking_completeness":"not_established_by_this_backfill",
        "no_trade_vs_missing":"not_inferred_from_absent_or_zero_volume_bars",
        "order_authorized":False}


def execute(store, provider, digest, universe, max_batches, retry_partial=False, clock=utcnow):
    if type(max_batches) is not int or not 1 <= max_batches <= MAX_BATCHES:
        raise ValueError("Bounded batch limit required")
    completed = 0
    for key, window, batch in pending_jobs(store,digest,universe,retry_partial):
        if completed == max_batches:
            break
        stats = capture_batch(store, provider, window, batch, clock=clock)
        # Successful/partial response checkpoints are persisted after canonical
        # writes. Crashes can repeat the last batch; Store.history deduplicates.
        store.put(STATE+digest+":"+key, stats)
        completed += 1
    return completed


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", type=Path, required=True)
    p.add_argument("--universe", type=Path, required=True)
    p.add_argument("--end-date", type=date.fromisoformat, required=True)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--max-batches", type=int, default=1, choices=range(1,MAX_BATCHES+1))
    p.add_argument("--retry-partial", action="store_true")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Explicitly perform existing read-only market calls")
    mode.add_argument("--report-only", action="store_true", help="Read the persisted aggregate progress without provider calls")
    args = p.parse_args(argv)
    try:
        now = utcnow()
        days = trading_days(args.end_date,args.days)
        if any(w.end > now or w.start.astimezone(timezone.utc) < now-timedelta(days=179)
               for d in days for w in windows(d)):
            raise ValueError("Require completed sessions inside historical entitlement window")
        digest, universe = load_plan(args.universe,days)
        if not args.database.is_file():
            raise ValueError("Existing collector database required")
        if args.execute:
            with exclusive_operation(args.database), closing(Store(args.database)) as store:
                if store.get("paused",False):
                    raise RuntimeError("collector_paused")
                if next(pending_jobs(store,digest,universe,args.retry_partial),None) is not None:
                    execute(store,Provider(Budget(store)),digest,universe,args.max_batches,args.retry_partial)
                print(json.dumps(report(store,digest,universe),sort_keys=True))
        elif args.report_only:
            # Use a read-only connection: reporting never initializes or writes schema.
            from types import SimpleNamespace
            with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True)) as db:
                def get(key):
                    row=db.execute("SELECT payload FROM collector_state WHERE name=?",(key,)).fetchone()
                    return json.loads(row[0]) if row else None
                print(json.dumps(report(SimpleNamespace(db=db,get=get),digest,universe),sort_keys=True))
        else:
            # Dry run: no Store constructor, schema change, lock or provider.
            print(json.dumps({"status":"plan_only","manifest_sha256":digest,
                "days":{d.isoformat():len(s) for d,s in universe.items()},
                "batches":sum(1 for _ in jobs(universe)), "order_authorized":False},sort_keys=True))
        return 0
    except Exception as exc:
        # No API response bodies, symbol list, raw records or credentials in log.
        print(json.dumps({"status":"backfill_stopped","error_type":type(exc).__name__,
                          "order_authorized":False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
