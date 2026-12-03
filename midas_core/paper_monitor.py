"""Record one read-only Webull PaperTrade account and SPY market-data observation."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

from midas_core.webull_paper import (
    SANDBOX_ENDPOINT, account_checks, create_trade_client, paper_request, read_position_rows,
    select_paper_account,
)
from midas_core.webull_position_observation import observe_account_positions
from midas_core.option_quotes import read_option_quote, quote_status


def market_snapshot(client):
    from webull.data.quotes.market_data import MarketData

    adapter = import_module("agents.02-mr-jones.webull_adapter")
    jones = import_module("agents.02-mr-jones.jones")
    market = MarketData(client.account_v2.client)
    response = paper_request("SPY bars", market.get_history_bar, "SPY", "US_ETF", "M1")
    group = adapter.history_group(response, "SPY")
    bars = adapter.normalize_history_response(group, "SPY")
    payload = adapter.build_payload("SPY", bars, SANDBOX_ENDPOINT)
    delay = group.get("delay_minutes")
    if type(delay) is int and delay >= 0:
        payload["source_delay_seconds"] = delay * 60
    analysis = jones.analyze(payload)
    return {"symbol": "SPY", "latest_bar_utc": bars[-1]["timestamp"],
            "source_delay_seconds": payload["source_delay_seconds"],
            "timeframes": [{"minutes": row["timeframe_minutes"], "bars": row["bars"], "status": row["status"]}
                           for row in analysis["timeframes"]]}


def poll(database, option_contract=None):
    report = {"observed_at": datetime.now(timezone.utc).isoformat(),
              "environment": "Webull PaperTrade sandbox", "account_class": "INDIVIDUAL_CASH"}
    stage = "connection"
    try:
        client = create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET"))
        stage = "account"
        account = select_paper_account(client, account_class=report["account_class"])
        stage = "positions"
        rows = read_position_rows(client, account["account_id"])
        report["position_observations"] = observe_account_positions(client, account["account_id"], rows)
        report["position_count"] = len(rows)
        stage = "account checks"
        checks = account_checks(client, account, rows)
        report.update(account=checks["account"], open_order_count=checks["open_order_count"])
        stage = "market data"
        report["market"] = market_snapshot(client)
        if option_contract:
            stage = "option quote"
            quote = read_option_quote(client, option_contract)
            report["option_quote"] = {**quote, "status": quote_status(quote),
                                      "checked_at": datetime.now(timezone.utc).isoformat()}
    except Exception:
        # SDK errors can include signed request details. Record only which read failed.
        report["failed_read"] = stage
    with closing(sqlite3.connect(database, timeout=30)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS paper_checks (id INTEGER PRIMARY KEY, report TEXT NOT NULL)")
        db.execute("INSERT INTO paper_checks(report) VALUES (?)", (json.dumps(report),))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("paper-monitor.sqlite3"))
    parser.add_argument("--status", action="store_true", help="Show the most recent stored observation")
    parser.add_argument("--option-contract", help="Record the delay and quote time for this OCC contract")
    args = parser.parse_args()
    if args.status:
        if not args.database.is_file():
            raise SystemExit("No monitor observations available")
        with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
            row = db.execute("SELECT report FROM paper_checks ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            raise SystemExit("No monitor observations available")
        report = json.loads(row[0])
    else:
        report = poll(args.database, args.option_contract)
    print(json.dumps(report, indent=2))
    return int("failed_read" in report)


if __name__ == "__main__":
    raise SystemExit(main())
