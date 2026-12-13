"""Windows sandbox observer and Newsboy. No handler for placement or claim release."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from midas_core.forward_observation import ROOT, fetch_bars, observe
from midas_core.launch_decisions import inputs, record_proposal
from midas_core.paper_session import contract_for
from midas_core.launch_ledger import initialize, inventory, read, save, score, settle
from midas_core.launch_newsboy import deliver_once, parts, summary
from midas_core.paper_account_probe import inspect_account, matched_account
from midas_core.paper_quote_probe import probe
from midas_core.session_calendar import ET, in_core_session, session_hours
from midas_core.telegram_alerts import TelegramAlerts
from midas_core.webull_paper import create_trade_client, paper_request
from midas_core.webull_position_observation import observe_account_positions

JOURNAL = Path(r"C:\Dev\midas_touch\webull-paper-orders.sqlite3")


def clock():
    return datetime.now(timezone.utc)


def sandbox():
    return create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET"))


def fetch_quotes(exact_contracts=()):
    from webull.data.quotes.market_data import MarketData
    from webull.data.quotes.option_market_data import OptionMarketData
    api = sandbox().account_v2.client
    return probe(lambda: paper_request("stock snapshot", MarketData(api).get_snapshot, "SPY", "US_ETF"),
                 lambda s: paper_request("option snapshot", OptionMarketData(api).get_option_snapshot,
                                         s, "US_OPTION"), clock, exact_contracts=exact_contracts)


def collect(directory):
    result = subprocess.run([sys.executable, "-B", str(ROOT/"agents/01-cronkite/cronkite.py"),
                             "--state", str(directory/"cronkite.sqlite3"), "--output", str(directory)],
                            capture_output=True, timeout=210, check=True)
    return [json.loads(line) for line in result.stdout.splitlines() if line.startswith(b"{")]


def failure(db, stage, exc):
    save(db, "failure", clock(), dict(stage=stage, error=type(exc).__name__))


def check_positions(db):
    current = inspect_account(sandbox(), JOURNAL, position_reader=observe_account_positions)
    at = datetime.fromisoformat(current["observed_at"])
    day = at.astimezone(ET).date()
    previous = read(db, day.isoformat(), "positions")
    last = datetime.fromisoformat(previous[-1]["observed_at"]) if previous else session_hours(day)[0]
    current["gap"] = (at-last).total_seconds() > 300
    save(db, "positions", at, current)
    return current


def signals(db, directory, *, trusted_review=None):
    day = clock().astimezone(ET).date().isoformat()
    prior = read(db, day, "forward")
    stories = []
    try:
        path = directory/"carnac_outbox.jsonl"
        stories = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    except Exception as exc:
        failure(db, "news input", exc)
    try:
        market = fetch_bars()
    except Exception as exc:
        failure(db, "bars", exc)
        market = dict(error=type(exc).__name__)
    reference = clock()
    requested = set()
    # Request both directions at the last completed bar, before selecting a side.
    try:
        for bar in market.get("bars", []):
            if datetime.fromisoformat(bar["timestamp"].replace("Z", "+00:00")) == (
                    reference.replace(second=0, microsecond=0) - timedelta(minutes=1)):
                for side in ("up", "down"):
                    requested.add(contract_for(reference.astimezone(ET).date(), side, bar["close"]).replace(" ", ""))
    except (KeyError, ValueError, TypeError, ArithmeticError, AttributeError) as exc:
        failure(db, "bar selection", exc)
        market = {"error":"invalid bars"}
        requested.clear()
    checks = read(db, day, "positions")
    if checks:
        for p in checks[-1].get("positions", []):
            symbol = p.get("contract_id") or ""
            if symbol.startswith("SPY" + reference.astimezone(ET).strftime("%y%m%d")):
                requested.add(symbol)
    quotes = None
    try:
        quotes = fetch_quotes(sorted(requested))
    except Exception as exc:
        failure(db, "quotes", exc)
    now = clock()
    if not in_core_session(now):
        return
    rules = json.loads((ROOT/"agents/04-carnac/rules.json").read_text(encoding="utf-8"))
    try:
        record = observe(stories, market, now, rules, provenance="paper_sandbox")
    except Exception as exc:
        failure(db, "input validation", exc)
        record = observe([], dict(error="input rejected"), now, rules, provenance="paper_sandbox")
    record["quotes"] = quotes
    if not (record.get("quotes") or {}).get("session_check_passed"):
        record["decision"]["reason"] += ". Missing, stale or unverified quote set"
    if record["order_authorized"] is not False or record["decision"]["action"] != "do_nothing":
        raise ValueError("Observation boundary")
    save(db, "forward", now, record)
    try:
        cost = inputs(directory, now)
    except Exception as exc:
        failure(db, "review costs", exc)
        cost = None
    position, readers = trusted_review() if trusted_review else (None, None)
    item = record_proposal(db, clock(), cost=cost, position=position, readers=readers)
    if item:
        save(db, "decision_review", clock(), dict(decision_id=item["proposal"]["decision"]["id"],
             cost=cost, reviewed_position=position.get("review_id") if position else None,
             risk_readers_present=readers is not None, order_authorized=False))
    else:
        failure(db, "expired proposal", ValueError())
    save(db, "ben", clock(), score(prior + [record], clock()))


def account_outcome(db, directory, now):
    day = now.astimezone(ET).date().isoformat()
    account = matched_account(sandbox(), JOURNAL)
    inv = inventory(JOURNAL, account, day)
    save(db, "inventory", now, inv)
    path = directory / ("settlement-" + day + ".json")
    if not path.is_file():
        return None
    evidence = json.loads(path.read_text(encoding="utf-8"))
    result = settle(inv, day, evidence)
    save(db, "settlement", now, dict(inputs=evidence, result=result))
    return result


def notify(db, now, kind, text):
    return deliver_once(db, now, kind, text, TelegramAlerts.from_environment()) == "sent"


def run(mode, db, directory, *, trusted_review=None):
    now = clock()
    local = now.astimezone(ET)
    bounds = session_hours(local.date())
    if mode in {"preopen", "check"}:
        TelegramAlerts.from_environment()
        if not os.getenv("WEBULL_APP_KEY") or not os.getenv("WEBULL_APP_SECRET"):
            raise ValueError("Missing credentials")
        save(db, "startup", now, dict(configuration_present=True, order_authorized=False))
        if mode == "preopen" and not bounds:
            return 0
        current = inspect_account(sandbox(), JOURNAL, position_reader=observe_account_positions)
        save(db, "preflight", now, current)
        account_outcome(db, directory, now)
        if current["open_order_count"] or current["position_count"]:
            if mode == "preopen":
                notify(db, now, "preopen", "MIDAS NEWSBOY | Sandbox holdings or orders at preflight. Review manually.")
            return 1
        return 0
    if not bounds:
        return 0
    start, end = bounds
    if mode == "daily":
        if local.hour < 18:
            return 0
        actual = None
        try:
            actual = account_outcome(db, directory, now)
        except Exception as exc:
            failure(db, "settlement", exc)
        previous = read(db, local.date().isoformat(), "daily")
        text = previous[0]["report"] if previous else summary(db, now, actual)
        for i, part in enumerate(parts(text)):
            if not notify(db, now, "daily" if not i else f"daily-{i+1}", part):
                return 1
        return 0
    if mode == "news":
        if start-timedelta(minutes=30) <= local < end:
            polls = collect(directory)
            save(db, "news", now, [{k:r.get(k) for k in ("source", "state", "new")} for r in polls])
        return 0
    if mode != "observe" or not start <= local < end+timedelta(minutes=5):
        return 0
    warning = None
    try:
        check = check_positions(db)
        if check["position_count"] or check["open_order_count"]:
            warning = "Sandbox holdings or open orders detected. Review manually."
        elif check["gap"]:
            warning = "Position check gap exceeded five minutes. Review the monitor."
    except Exception as exc:
        failure(db, "positions", exc)
        warning = "Position check failed. Verify the sandbox manually."
    if warning:
        try:
            notify(db, now, warning, "MIDAS NEWSBOY | WEBULL PAPER | " + warning)
        except Exception as exc:
            failure(db, "notification", exc)
    if local < end:
        signals(db, directory, trusted_review=trusted_review)
    return int(bool(warning))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "preopen", "news", "observe", "daily"])
    args = parser.parse_args()
    directory = Path(os.environ["LOCALAPPDATA"]) / "Midas" / "Launch"
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory/"launch.sqlite3", timeout=15)) as db:
        initialize(db, clock())
        try:
            return run(args.mode, db, directory)
        except Exception as exc:
            failure(db, args.mode, exc)
            if args.mode in {"preopen", "observe", "news"}:
                try:
                    notify(db, clock(), "failure-" + args.mode,
                           "MIDAS NEWSBOY | Observer failure. Check PC task " + args.mode + ".")
                except Exception as error:
                    failure(db, "notice", error)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
