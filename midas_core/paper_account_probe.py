"""Compare a single-account journal with the sandbox. No order authority."""
import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from midas_core.webull_account_snapshot import equity_usd
from midas_core.webull_paper import (
    _open_order_count, create_trade_client, paper_request, read_position_rows,
)


def matched_account(client, journal):
    uri = journal.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        keys = db.execute("SELECT DISTINCT account_key FROM webull_paper_submissions LIMIT 2").fetchall()
    if len(keys) != 1:
        raise ValueError("Expected one journal account")
    accounts = paper_request("account list", client.account_v2.get_account_list)
    if not isinstance(accounts, list):
        raise ValueError("Invalid account list")
    matches = []
    for row in accounts:
        account = row.get("account_id") if isinstance(row, dict) else None
        if not isinstance(account, str) or not account.strip():
            raise ValueError("Invalid account identifier")
        if hashlib.sha256(account.encode()).hexdigest() == keys[0][0]:
            matches.append(account)
    if len(matches) != 1:
        raise ValueError("Expected one matching sandbox account")
    return matches[0]


def inspect_account(client, journal, *, position_reader=None):
    account = matched_account(client, journal)
    balance = paper_request("balance", client.account_v2.get_account_balance, account)
    equity_usd(balance, account)
    positions = read_position_rows(client, account)
    orders = _open_order_count(client.order_v3, account)
    report = dict(observed_at=datetime.now(timezone.utc).isoformat(),
                journal_account_matched=True, positive_usd_equity=True,
                position_count=len(positions), open_order_count=orders,
                order_authorized=False)
    if position_reader:
        report["positions"] = position_reader(client, account, positions)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", required=True, type=Path)
    args = parser.parse_args()
    try:
        client = create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET"))
        report = inspect_account(client, args.journal)
    except Exception as exc:
        print(json.dumps(dict(probe_error=type(exc).__name__, order_authorized=False)))
        return 1
    print(json.dumps(report))
    return int(bool(report["position_count"] or report["open_order_count"]))


if __name__ == "__main__":
    raise SystemExit(main())
