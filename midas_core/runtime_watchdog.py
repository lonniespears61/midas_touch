"""Monitor the deployed paper tasks without opening a broker connection or changing state."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from midas_core.observer_watchdog import deliver, flat, sample
from midas_core.session_calendar import ET, session_hours
from midas_core.watchdog_windows import protected_url, task_states

MONITOR = Path(r"C:\Dev\midas_touch\paper-monitor.sqlite3")


def reader(path):
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    return closing(sqlite3.connect(uri, uri=True, timeout=0.5))


def monitor_ok(path, now):
    # This separate five-minute sandbox task is scheduled continuously.
    with reader(path) as db:
        raw, = db.execute("SELECT report FROM paper_checks ORDER BY id DESC LIMIT 1").fetchone()
    row = json.loads(raw)
    age = now - datetime.fromisoformat(row["observed_at"])
    return (timedelta(0) <= age <= timedelta(minutes=6)
            and row["environment"] == "Webull PaperTrade sandbox" and "failed_read" not in row
            and all(type(row[k]) is int and row[k] == 0 for k in ("position_count", "open_order_count")))


def critical(path, now):
    """Detect committed faults even while the observer is still writing a cycle."""
    day = now.astimezone(ET).date().isoformat()
    with reader(path) as db:
        db.execute("BEGIN")
        for kind in ("failure", "positions", "forward", "preflight"):
            row = db.execute("SELECT stamp,payload FROM launch WHERE day=? AND kind=? "
                             "ORDER BY stamp DESC LIMIT 1", (day, kind)).fetchone()
            if not row:
                continue
            age = now - datetime.fromisoformat(row[0])
            if age > timedelta(seconds=60):
                continue
            data = json.loads(row[1])
            if age.total_seconds() < 0 or kind == "failure":
                return True
            if kind in ("positions", "preflight"):
                if not flat(data) or (kind == "positions" and data.get("gap") is not False):
                    return True
            elif (data.get("order_authorized") is not False or data.get("market_error") is not None
                  or type(data.get("delay_minutes")) is not int or data["delay_minutes"] != 0
                  or (data.get("quotes") or {}).get("session_check_passed") is not True):
                return True
        return bool(db.execute("SELECT 1 FROM newsboy WHERE day=? AND state='unconfirmed' LIMIT 1",
                               (day,)).fetchone())


def assessment(ledger, monitor, now, state):
    """No trading or price expectations outside the exchange session."""
    try:
        if state not in ("ready", "observing") or not monitor_ok(monitor, now):
            return "fail"
        local = now.astimezone(ET)
        bounds = session_hours(local.date())
        if critical(ledger, now):
            return "fail"
        # Preflight starts 08:30 Eastern and has a three-minute task limit.
        if (local.hour, local.minute) < (8, 33) or local.weekday() >= 5:
            return "ok"
        if bounds:
            opening, end = bounds
            # Never certify a partially written cycle. A guard defers to the next
            # scan, while a heartbeat must have complete evidence when due.
            if state == "observing" or any(t <= local < t + timedelta(seconds=35)
                                            for t in (opening, end)):
                return "pending"
        return sample(ledger, now, runtime=True)
    except Exception:
        return "fail"


def check(ledger, monitor, states, *, send=False, guard=False, clock=None):
    """Only the minute task can signal recovery. The guard sends at most one failure."""
    clock = clock or (lambda: datetime.now(timezone.utc))
    outcome = None
    seen = False
    for line in states:
        seen = True
        result = assessment(ledger, monitor, clock(), line.strip())
        if guard:
            if result == "fail" and outcome is None:
                outcome = deliver("fail") if send else "fail"
            continue
        if result == "pending":
            result = "fail"
        return deliver(result) if send else result
    if guard and seen:
        return outcome or "watching"
    return deliver("fail") if send else "fail"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--guard", action="store_true")
    args = parser.parse_args()
    ledger = Path(os.environ["LOCALAPPDATA"]) / "Midas" / "Launch" / "launch.sqlite3"
    try:
        if args.send:
            os.environ["MIDAS_HEALTHCHECKS_URL"] = protected_url()
        states = task_states(args.guard, require_guard=args.send and not args.guard)
        result = check(ledger, MONITOR, states, send=args.send, guard=args.guard)
    except Exception:
        result = "delivery_failed"
    print(result)
    return {"ok": 0, "watching": 0, "fail": 1, "delivery_failed": 2}[result]


if __name__ == "__main__":
    raise SystemExit(main())
