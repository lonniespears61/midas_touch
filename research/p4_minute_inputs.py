"""Offline DBN input checks. No file discovery, strategy selection, or authorization.

Callers supply a dated instrument mapping, an independently frozen strike universe
and records already selected for one session. A CBBO interval can carry forward
an older quote, so a clean interval never certifies executable quote freshness.
"""
import csv
import io
import re
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
MINUTE = 60_000_000_000
UNDEFINED_PRICE = 2**63 - 1
OHLCV_1M, CBBO_1M = 33, 193
FIELDS = ("expiration","strike","right","timestamp","bid","ask","bid_size","ask_size","underlying")


def _minute(ns):
    if type(ns) is not int or ns <= 0 or ns % MINUTE:
        raise ValueError("Expected an exact UTC nanosecond minute boundary")
    return datetime.fromtimestamp(ns // 1_000_000_000, timezone.utc)


def _price(raw):
    if type(raw) is not int or not 0 < raw < UNDEFINED_PRICE:
        raise ValueError("Missing or invalid DBN price")
    return Decimal(raw).scaleb(-9)


def _bounds(start, end):
    if (start.utcoffset() is None or end.utcoffset() is None or not start < end
            or start.astimezone(NY).date() != end.astimezone(NY).date()):
        raise ValueError("Provide one ordered, timezone-aware session")


def completed_spot(bars, spy_id, session_open, decision):
    """OHLCV ts_event marks the start. Never use an incomplete or stale bar."""
    _bounds(session_open, decision)
    selected = None
    for bar in bars:
        if bar.instrument_id != spy_id:
            continue
        if int(bar.rtype) != OHLCV_1M:
            raise ValueError("Expected OHLCV-1m")
        start = _minute(bar.ts_event)
        end = _minute(bar.ts_event + MINUTE)
        if start < session_open or end > decision:
            continue
        if selected and end <= selected[0]:
            raise ValueError("Duplicate or out-of-order SPY bar")
        selected = end, bar
    if not selected or (decision-selected[0]).total_seconds() > 60:
        raise ValueError("Missing or stale completed SPY bar")
    return _price(selected[1].close), selected[0]


def quote_csv(records, symbols, session_open, cutoff):
    """Return a diagnostic CSV for Ben. The mapping alone is not a listing history."""
    _bounds(session_open, cutoff)
    day = session_open.astimezone(NY).date()
    rows = {}
    for record in records:
        if int(record.rtype) != CBBO_1M:
            raise ValueError("Expected CBBO-1m")
        end = _minute(record.ts_recv)
        if not session_open < end <= cutoff:
            continue
        match = re.fullmatch(r"SPY *(\d{6})([CP])(\d{8})", symbols.get(record.instrument_id, ""))
        if not match or match[1] != day.strftime("%y%m%d") or not int(match[3]):
            raise ValueError("Unmapped or mismatched same-day SPY option")
        strike = Decimal(match[3]).scaleb(-3)
        key = end, strike, match[2]
        if key in rows:
            raise ValueError("Ambiguous contract minute")
        bid, ask = _price(record.bid_px_00), _price(record.ask_px_00)
        sizes = record.bid_sz_00, record.ask_sz_00
        if bid > ask or any(type(v) is not int or not 0 < v < 2**32-1 for v in sizes):
            raise ValueError("Crossed or unavailable CBBO")
        rows[key] = (day, strike, match[2], end.isoformat(), bid, ask, *sizes, "SPY")
    if not rows:
        raise ValueError("No usable contract minutes")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows[k] for k in sorted(rows))
    return {"csv":stream.getvalue(), "quote_freshness_verified":False,
            "strike_universe_verified":False, "activation_authorized":False}
