"""Read-only Priority 5 evidence checklist. Never authorizes an order."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from midas_core.session_calendar import ET, in_core_session
from midas_core.option_quotes import quote_status


def inspect(db, now):
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    day = now.astimezone(ET).date().isoformat()

    def latest(kind):
        item = db.execute(
            "SELECT stamp,payload FROM launch WHERE day=? AND kind=? ORDER BY stamp DESC LIMIT 1",
            (day, kind)).fetchone()
        if item is None:
            return None
        at = datetime.fromisoformat(item[0])
        if at.utcoffset() is None or at > now:
            return None
        return json.loads(item[1])

    def gate(value):
        return "observed" if value is True else "blocked" if value is False else "unverified"

    account = latest("preflight")
    inventory = latest("inventory")
    forward = latest("forward")
    position = latest("positions")
    decision = latest("decision_review")
    daily = latest("daily")
    account_ok = None if account is None else (
        account.get("journal_account_matched") is True
        and account.get("positive_usd_equity") is True
        and account.get("order_authorized") is False
        and type(account.get("open_order_count")) is int
        and account["open_order_count"] == 0
        and type(account.get("position_count")) is int
        and account["position_count"] == 0)
    journal_ok = None
    unresolved = incomplete = None
    if inventory is not None:
        u, i = inventory.get("unresolved"), inventory.get("incomplete_lineage")
        if isinstance(u, list):
            unresolved = len(u)
        if isinstance(i, list):
            incomplete = len(i)
        elif type(i) is int and i >= 0:
            incomplete = i
        journal_ok = (inventory.get("status") == "observed"
                      and unresolved == 0 and incomplete == 0)
    quote_ok = size_ok = None
    if forward and forward.get("provenance") == "paper_sandbox":
        q = forward.get("quotes")
        if q is not None:
            options = q.get("options", {})
            rows = [q.get("underlying", {}), *options.values()]
            try:
                quote_ok = (in_core_session(now)
                            and q.get("session_check_passed") is True
                            and len(options) >= 2
                            and all(quote_status(r, int(now.timestamp()*1000)) == "fresh"
                                    for r in rows))
                size_ok = (quote_ok and all(type(r.get(k)) is int and r[k] > 0
                                           for r in options.values()
                                           for k in ("bid_size", "ask_size")))
            except (KeyError, ValueError, TypeError, ArithmeticError):
                quote_ok = size_ok = False
    monitor_ok = None
    if position:
        at = datetime.fromisoformat(position["observed_at"])
        monitor_ok = (at.utcoffset() is not None
                      and 0 <= (now-at).total_seconds() <= 300
                      and position.get("gap") is False)
    # Reader presence and cost estimates are not reconciled funds or actual fees.
    return dict(session=day, checked_at=now.isoformat(),
                paper_account_preflight=gate(account_ok),
                journal_reconciliation=gate(journal_ok),
                unresolved_claims=unresolved, incomplete_chains=incomplete,
                current_quote_freshness=gate(quote_ok),
                displayed_liquidity=gate(size_ok),
                latest_position_monitor=gate(monitor_ok),
                research_cost_input_present=bool(decision and decision.get("cost")),
                risk_readers_reported_present=bool(decision and decision.get("risk_readers_present")),
                daily_report_recorded=daily is not None,
                daily_financial_status=daily.get("financial_status") if daily else None,
                actual_broker_lifecycle="requires independent acceptance",
                strategy_validation="requires independent acceptance",
                priority5_accepted=False, order_authorized=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, required=True)
    args = p.parse_args()
    try:
        uri = args.ledger.resolve(strict=True).as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            result = inspect(db, datetime.now(timezone.utc))
        print(json.dumps(result, indent=2))
        # Never interpret this evidence report's exit status as permission to trade.
        return 0
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        print(json.dumps(dict(evidence="unavailable", priority5_accepted=False,
                              order_authorized=False)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
