"""Read-only scheduled paper readiness, restart checks and closing reconciliation."""
import argparse
import hashlib
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path

from midas_core import launch_pc as pc
from midas_core.launch_ledger import initialize, save
from midas_core.launch_newsboy import deliver_once
from midas_core.observer_watchdog import flat
from midas_core.option_quotes import quote_status
from midas_core.paper_fill_report import fill_inventory
from midas_core.priority5_readiness import inspect
from midas_core.runtime_watchdog import MONITOR, assessment, reader
from midas_core.session_calendar import ET, session_hours
from midas_core.telegram_alerts import TelegramAlerts
from midas_core.watchdog_windows import protected_url, task_states

MONDAY = date(2026, 12, 14)


def due(mode, now):
    if now.utcoffset() is None:
        raise ValueError("Aware time required")
    local = now.astimezone(ET)
    hours = session_hours(local.date())
    if not hours:
        return False
    start, close = hours
    if mode == "morning":
        return local.date() == MONDAY and start + timedelta(minutes=1) <= local < close
    if mode == "close":
        return local >= close + timedelta(minutes=5)
    return False


def account():
    return pc.inspect_account(pc.sandbox(), pc.JOURNAL, position_reader=pc.observe_account_positions)


def audit(journal, client):
    """Status-only queries. Barry's local migrations and observations stay on a disposable copy."""
    identity = pc.matched_account(client, journal)
    key = hashlib.sha256(identity.encode()).hexdigest()
    with tempfile.TemporaryDirectory() as tmp, reader(journal) as src:
        snapshot = Path(tmp) / "audit.sqlite3"
        version = src.execute("PRAGMA data_version").fetchone()
        with closing(sqlite3.connect(snapshot)) as dst:
            src.backup(dst)
        adapter = import_module("agents.06-barry.webull_paper_orders")
        broker = adapter.WebullPaperOrders(identity, snapshot)
        reports = broker.reconcile_submissions()
        evidence = fill_inventory(snapshot, key, account_id=identity)
        if version != src.execute("PRAGMA data_version").fetchone():
            raise ValueError("Journal changed during review")
        return dict(unresolved=len(evidence["unresolved"]), incomplete=len(evidence["incomplete_lineage"]),
                    status_errors=sum(r.get("resolved") is not True for r in reports),
                    claims=evidence["claim_count"])


def quotes_ok(data, now):
    """Opening diagnostic, never a substitute for Barry's exact-contract check."""
    day = now.astimezone(ET).date()
    hours = session_hours(day)
    if not hours or not hours[0] <= now < hours[1]:
        return False
    options = data["options"]
    prefix = f"SPY{day:%y%m%d}"
    if not (data.get("source") == "Webull PaperTrade sandbox"
            and data.get("order_authorized") is False and data.get("session_check_passed") is True
            and data.get("all_quotes_fresh_at_receipt") is True and not data["missing"]
            and data["underlying"]["symbol"] == "SPY" and len(options) == 2):
        return False
    strikes = set()
    sides = set()
    for symbol, row in options.items():
        if (symbol != row["symbol"] or not symbol.startswith(prefix) or len(symbol) != len(prefix)+9
                or not symbol[-8:].isdigit() or not all(type(row.get(k)) is int and row[k] > 0
                                                       for k in ("bid_size", "ask_size"))):
            return False
        strikes.add(symbol[-8:])
        sides.add(symbol[-9])
    return (sides == {"C", "P"} and len(strikes) == 1 and
            all(quote_status(row, int(now.timestamp()*1000)) == "fresh"
                and hours[0] <= datetime.fromtimestamp(row["quote_time"]/1000, timezone.utc) <= now
                for row in (data["underlying"], *options.values())))


def assess(mode, directory):
    result = dict(order_authorized=False, operational=False, account=False, journal=None,
                  costs=False, risk_readers=False, observer=False, quotes=False, errors=[])
    try:
        result["account"] = flat(account())
    except Exception:
        result["errors"].append("account")
    try:
        result["journal"] = audit(pc.JOURNAL, pc.sandbox())
    except Exception:
        result["errors"].append("journal")
    try:
        now = pc.clock()
        result["costs"] = pc.inputs(directory, now) is not None
    except Exception:
        result["errors"].append("cost")
    try:
        ledger = directory/"launch.sqlite3"
        with reader(ledger) as db:
            info = inspect(db, pc.clock())
        result["risk_readers"] = info["risk_readers_reported_present"]
        states = list(task_states(False))
        result["observer"] = len(states) == 1 and assessment(
            ledger, MONITOR, pc.clock(), states[0].strip()) == "ok"
    except Exception:
        result["errors"].append("observer")
    if mode == "morning":
        try:
            data = pc.fetch_quotes()
            result["quotes"] = quotes_ok(data, pc.clock())
        except Exception:
            result["errors"].append("quotes")
    result["operational"] = (result["account"] and result["observer"] and not result["errors"]
                             and (mode == "close" or result["quotes"]))
    return result


def message(mode, result, now):
    title = "Opening readiness" if mode == "morning" else "Closing reconciliation"
    status = "GREEN" if result["operational"] else "RED"
    journal = result["journal"]
    text = [f"MIDAS NEWSBOY | {title} | {now.astimezone(ET):%Y-%m-%d %H:%M} ET",
            f"{status} | Paper observation" + (" is operational." if result["operational"] else " needs review."),
            "RED | Paper orders are NOT PERMITTED. Supervised release required.",
            "GREEN | Sandbox account matched and flat." if result["account"]
            else "RED | Account or holdings need review."]
    if mode == "morning":
        text.append("GREEN | Fresh SPY and same-day call/put quotes verified." if result["quotes"]
                    else "RED | Fresh session quotes or displayed sizes unverified.")
    if not result["observer"]:
        text.append("RED | Check scheduled observation and feeds.")
    if journal is None or any(journal[k] for k in ("unresolved", "incomplete", "status_errors")):
        text.append("RED | Journal reconciliation remains incomplete. Keep the hold.")
    text.append("RED | Risk and cost approvals remain unverified.")
    if mode == "close":
        text.append("RED | Net results remain provisional pending reconciliation and actual costs.")
    return "\n".join(text)


def report(mode, directory, *, send=False):
    now = pc.clock()
    if not due(mode, now):
        return "idle"
    if not send:
        return "dry_run"
    day = now.astimezone(ET).date().isoformat()
    kind = "session-" + mode
    with closing(sqlite3.connect(directory/"readiness.sqlite3", timeout=10)) as db:
        initialize(db, now)
        prior = db.execute("SELECT state FROM newsboy WHERE day=? AND kind=?", (day, kind)).fetchone()
        if prior:
            return prior[0]
        result = assess(mode, directory)
        stamp = pc.clock()
        if stamp < now or stamp.astimezone(ET).date() != now.astimezone(ET).date() or not due(mode, stamp):
            return "expired"
        save(db, kind, stamp, result)
        return deliver_once(db, stamp, kind, message(mode, result, stamp), TelegramAlerts.from_environment())


def verify_environment(directory):
    """No send and no placement. Verify the actual scheduled logon can read all dependencies."""
    TelegramAlerts.from_environment()
    if not protected_url() or not flat(account()):
        return False
    with reader(directory/"launch.sqlite3") as db:
        db.execute("SELECT stamp FROM launch LIMIT 1").fetchone()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "morning", "close"])
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    directory = Path(os.environ["LOCALAPPDATA"]) / "Midas" / "Launch"
    try:
        if args.mode == "check":
            return 0 if verify_environment(directory) else 1
        state = report(args.mode, directory, send=args.send)
        print(state)
        return 0 if state in ("sent", "idle", "dry_run") else 1
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
