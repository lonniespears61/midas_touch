"""Offline US equity core sessions used for SPY observation and paper gates."""
import calendar
import json
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
_TABLE = json.loads(Path(__file__).with_name("xnys_sessions.json").read_text())
_CLOSED = frozenset(_TABLE["closed"])

def session_hours(day):
    key = day.isoformat()
    if not _TABLE["start"] <= key <= _TABLE["end"]:
        raise ValueError("Exchange calendar does not cover this date")
    if key in _TABLE["special"]:
        bounds = _TABLE["special"][key]
    elif day.weekday() >= 5 or key in _CLOSED:
        return None
    else:
        bounds = ("09:30", "16:00")
    return tuple(datetime.combine(day,time.fromisoformat(v),ET) for v in bounds)

def in_core_session(now):
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    bounds = session_hours(now.astimezone(ET).date())
    return bool(bounds and bounds[0] <= now < bounds[1])

def validate_sessions(dates, count):
    if type(count) is not int or not dates:
        raise ValueError("Exchange session dates and monthly count required")
    parsed = [date.fromisoformat(x) for x in dates]
    if dates != [x.isoformat() for x in parsed] or any(session_hours(x) is None for x in parsed):
        raise ValueError("Expected verified exchange sessions")
    year, month = parsed[0].year, parsed[0].month
    if any((d.year,d.month) != (year,month) for d in parsed):
        raise ValueError("Expected one calendar month")
    actual = sum(session_hours(date(year,month,d)) is not None for d in range(1,calendar.monthrange(year,month)[1]+1))
    if count != actual:
        raise ValueError(f"Monthly trading-day denominator differs from XNYS ({actual})")
