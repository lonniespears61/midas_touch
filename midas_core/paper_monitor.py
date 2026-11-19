"""Record one read-only Webull PaperTrade account and SPY market-data observation."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

from midas_core.webull_paper import SANDBOX_ENDPOINT, create_trade_client, paper_request, run_connection_check


def market_snapshot(client):
    from webull.data.quotes.market_data import MarketData

    adapter = import_module("agents.02-mr-jones.webull_adapter")
    jones = import_module("agents.02-mr-jones.jones")
    market = MarketData(client.account_v2.client)
    response = paper_request("SPY bars", market.get_history_bar, "SPY", "US_ETF", "M1")
    bars = adapter.normalize_history_response(response, "SPY")
    analysis = jones.analyze(adapter.build_payload("SPY", bars, SANDBOX_ENDPOINT))
    return {"symbol": "SPY", "latest_bar_utc": bars[-1]["timestamp"],
            "timeframes": [{"minutes": row["timeframe_minutes"], "bars": row["bars"], "status": row["status"]}
                           for row in analysis["timeframes"]]}


def poll(database):
    report = {"observed_at": datetime.now(timezone.utc).isoformat(),
              "environment": "Webull PaperTrade sandbox", "account_class": "INDIVIDUAL_CASH"}
    stage = "connection"
    try:
        client = create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET"))
        stage = "account"
        account = run_connection_check(client, account_class="INDIVIDUAL_CASH")
        report.update(position_count=account["position_count"], open_order_count=account["open_order_count"])
        stage = "market data"
        report["market"] = market_snapshot(client)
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
        report = poll(args.database)
    print(json.dumps(report, indent=2))
    return int("failed_read" in report)


if __name__ == "__main__":
    raise SystemExit(main())
