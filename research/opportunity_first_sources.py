"""Read-only adapters for existing MIDAS market evidence; no new requests.

Stock paths come from canonical collector minute bars and a dated local admission
manifest. Option paths use the existing locally verified PR #103 exact-contract
decoder; cached normalized day files can instead enter the core CLI directly.
"""
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing
from decimal import Decimal

from midas_core.collector_service import eligible, event_time
from midas_core.session_calendar import ET, session_hours
from midas_core.webull_evidence import stamp
from research.opportunity_first_replay import Point, digest, NANO

DECODER_SHA256="5cad640a64fd8d272b85f078b67ea21e1882fa02973efe07c9a79cb01fbb3edb"


def previous(day):
    day-=timedelta(days=1)
    while session_hours(day) is None:day-=timedelta(days=1)
    return day


def stock_loader(database, cohort_path):
    cohort=json.loads(cohort_path.read_text(encoding="utf-8-sig"))
    if (not isinstance(cohort.get("source"),str) or not cohort["source"].strip()
        or not isinstance(cohort.get("by_date"),dict) or not database.is_file()):
        raise ValueError("Verified dated local stock universe and existing database required")
    days=sorted(cohort["by_date"])
    def read(day):
        d=date.fromisoformat(day);bounds=session_hours(d)
        if not bounds:raise ValueError("Invalid stock cohort day")
        cutoff=datetime.combine(d,time(3),ET)
        prior_close=session_hours(previous(d))[1]
        # Each row is the existing eligibility adapter's verified field/date/source
        # evidence. Filter the supplied universe as it existed at 03:00 ET.
        supplied=cohort["by_date"][day]
        if not isinstance(supplied,list) or any(not isinstance(x,dict) for x in supplied):
            raise ValueError("Expected local dated eligibility rows")
        if len({x.get("symbol") for x in supplied})!=len(supplied):
            raise ValueError("Duplicate dated candidate")
        selected=sorted((x for x in supplied if eligible(x,cutoff)),
                key=lambda x:(-Decimal(str(x["price"]))/Decimal(str(x["previous_close"])),x["symbol"]))[:20]
        paths=[];hasher=hashlib.sha256()
        hasher.update(digest(supplied).encode())
        with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            for candidate in selected:
                symbol=candidate["symbol"]
                rows=[]
                for event,payload in db.execute(
                    """SELECT event_at,payload FROM market_bars WHERE category='US_STOCK'
                    AND symbol=? AND event_at>=? AND event_at<? ORDER BY event_at""",
                    (symbol,stamp(prior_close-timedelta(minutes=1)),stamp(bounds[1]))):
                    obj=json.loads(payload)
                    at=event_time(event)+timedelta(minutes=1)
                    if event_time(obj["time"])!=event_time(event):
                        raise ValueError("Inconsistent stored bar timestamp")
                    rows.append({"at":at.isoformat(),"close":obj["close"],"volume":obj["volume"]})
                    hasher.update((symbol+event+payload).encode())
                paths.append(dict(instrument=symbol,basis="stock_close_proxy",rows=rows))
        return paths,{"source":cohort["source"],"daily_sha256":hasher.hexdigest(),
                      "supplied_symbols":len(supplied),"qualified_symbols":len(selected),
                      "historical_availability":"completed_bar_proxy","market_wide_coverage":"as supplied, not inferred"}
    return days,read


def archive_day(start):
    """Databento query starts are ISO dates/times or integer epoch nanoseconds."""
    if type(start) is int:
        # Exact integer conversion; reject seconds/milliseconds masquerading
        # as nanoseconds, rather than silently assigning a 1970 session.
        seconds, _ = divmod(start, NANO)
        if not 946684800 <= seconds < 4102444800:
            raise ValueError("Expected archive start in epoch nanoseconds")
        day=datetime.fromtimestamp(seconds,timezone.utc).date()
    elif isinstance(start,str):
        if len(start)==10:
            day=date.fromisoformat(start)
        else:
            instant=datetime.fromisoformat(start.replace("Z","+00:00"))
            if instant.utcoffset() is None:
                raise ValueError("Expected aware archive start")
            day=instant.astimezone(timezone.utc).date()
    else:
        raise ValueError("Invalid archive query start")
    if session_hours(day) is None:
        raise ValueError("Unexpected non-session archive date")
    return day.isoformat()


def option_loader(root, decoder_path=None):
    # Reuse the existing local decoder established on PR #103. Do not silently
    # substitute SPY underlying bars for the option's own time series.
    if decoder_path is None:
        from research.learn_option_quotes import read_day
    else:
        # Explicit local existing Codex source, not remote or discovered code.
        # Verify its known reviewed version before selecting it on CLI.
        import importlib.util
        if decoder_path.name!="learn_option_quotes.py" or not decoder_path.is_file():
            raise ValueError("Existing local exact-contract decoder required")
        if hashlib.sha256(decoder_path.read_text(encoding="utf-8").encode()).hexdigest()!=DECODER_SHA256:
            raise ValueError("Decoder differs from verified PR 103 source")
        spec=importlib.util.spec_from_file_location("midas_existing_option_decoder",decoder_path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        read_day=module.read_day
    index={}
    for p in root.glob("*/metadata.json"):
        q=json.loads(p.read_text())["query"]
        if q.get("dataset")!="OPRA.PILLAR" or q.get("schema")!="cbbo-1m":
            raise ValueError("Exact OPRA development archive required")
        day=archive_day(q["start"])
        if day in index:raise ValueError("Duplicate option session manifest")
        index[day]=p.parent
    def read(day):
        actual,streams,rejected,source_hash=read_day(index[day])
        if actual.isoformat()!=day:raise ValueError("Unexpected archive date")
        if not streams:raise ValueError("No usable exact-contract option paths; do not checkpoint as complete")
        paths=[]
        for symbol,quotes in streams.items():
            if not all(q.at%NANO==0 for q in quotes):
                raise ValueError("Expected integral-second interval clock")
            # Existing decoder supplies nanounit quote prices, never invented
            # bid/ask or receipt timestamps. Displayed size isn't a fill.
            paths.append(dict(instrument=symbol,basis="option_interval_quote",
                    right=symbol[-9],points=[Point(q.at//NANO,q.bid,q.ask) for q in quotes]))
        return paths,{"source_sha256":source_hash,"rejected":rejected,
                      "historical_availability":"CBBO interval end proxy"}
    return sorted(index),read
