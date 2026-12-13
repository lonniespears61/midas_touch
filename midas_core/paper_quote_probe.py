"""Read-only SPY and same-day option quote diagnostic. No order API calls."""
import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo
from midas_core.market_archive import cutoff
from midas_core.option_quotes import quote_status, displayed_size
from midas_core.session_calendar import in_core_session

ET = ZoneInfo("America/New_York")


def status(row, received):
    if received.utcoffset() is None:
        raise ValueError("Aware receipt required")
    snapshot = {k:row.get(k) for k in ("symbol","bid","ask","quote_time","delay_minutes")}
    snapshot.update(bid_size=displayed_size(row.get("bid_size")),
                    ask_size=displayed_size(row.get("ask_size")))
    timestamp = snapshot["quote_time"]
    now_ms = int(received.timestamp()*1000)
    return {**snapshot,"received_at":received.isoformat(),
            "age_ms":now_ms-timestamp if type(timestamp) is int else None,
            "quote_status":quote_status(snapshot,now_ms)}


def probe(read_stock, read_options, clock, *, exact_contracts=()):
    """Batch the diagnostic pair with explicitly requested same-day SPY contracts."""
    stocks = read_stock()
    received = clock()
    if not isinstance(stocks,list) or len(stocks)!=1 or stocks[0].get("symbol")!="SPY":
        raise ValueError("Missing unique SPY snapshot")
    stock = status(stocks[0],received)
    # Use a candidate strike for diagnostics. Only a matching broker response
    # establishes that the option exists. This does not enumerate the chain.
    price = Decimal(str(stocks[0].get("price")))
    if not price.is_finite() or price<=0:
        raise ValueError("Missing underlying reference price")
    strike = int(price.quantize(Decimal("1"),rounding=ROUND_HALF_UP))*1000
    day = received.astimezone(ET).date()
    symbols = [f"SPY{day:%y%m%d}{right}{strike:08d}" for right in ("C","P")]
    for contract in exact_contracts:
        if not isinstance(contract, str):
            raise ValueError("Invalid exact SPY contract")
        symbol = contract.replace(" ", "")
        if not re.fullmatch(rf"SPY{day:%y%m%d}[CP][0-9]{{8}}", symbol):
            raise ValueError("Expected exact same-day SPY option contract")
        if symbol not in symbols:
            symbols.append(symbol)
    rows = read_options(",".join(symbols))
    checked = clock()
    if checked < received or checked.astimezone(ET).date() != day:
        raise ValueError("Unstable clock across snapshot reads")
    if not isinstance(rows,list):
        raise ValueError("Invalid option snapshot response")
    options = {}
    for row in rows:
        symbol=row.get("symbol")
        if symbol not in symbols or symbol in options:
            raise ValueError("Unexpected or duplicate option")
        options[symbol]=status(row,checked)
    quotes = [stock, *options.values()]
    fresh = len(options) == len(symbols) and all(q["quote_status"] == "fresh" for q in quotes)
    final_ms = int(checked.timestamp()*1000)
    passed = (fresh and in_core_session(received) and in_core_session(checked)
              and all(quote_status(q, final_ms) == "fresh"
                      and in_core_session(datetime.fromtimestamp(q["quote_time"]/1000, timezone.utc))
                      for q in quotes))
    liquidity = {symbol: {side: ("unverified" if row[side+"_size"] is None else
                                "available" if row[side+"_size"] > 0 else "empty")
                          for side in ("bid", "ask")} for symbol, row in options.items()}
    return {"source":"Webull PaperTrade sandbox","observed_at":checked.isoformat(),
            "displayed_liquidity":liquidity,
            "underlying":stock,"options":options,"missing":sorted(set(symbols)-options.keys()),
            "all_quotes_fresh_at_receipt":fresh,"session_check_passed":passed,"order_authorized":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",required=True,type=Path)
    parser.add_argument("--require-core", action="store_true",
                        help="Only sample during core hours and require simultaneous freshness")
    args=parser.parse_args()
    if args.require_core and not in_core_session(datetime.now(timezone.utc)):
        print(json.dumps(dict(session_check_passed=False, reason="outside core session", order_authorized=False)))
        return 1
    from webull.data.quotes.market_data import MarketData
    from webull.data.quotes.option_market_data import OptionMarketData
    from midas_core.webull_paper import create_trade_client,paper_request
    api=create_trade_client(os.getenv("WEBULL_APP_KEY"),os.getenv("WEBULL_APP_SECRET")).account_v2.client
    try:
        report=probe(lambda:paper_request("stock snapshot",MarketData(api).get_snapshot,"SPY","US_ETF"),
                     lambda symbols:paper_request("option snapshot",OptionMarketData(api).get_option_snapshot,symbols,"US_OPTION"),
                     lambda:datetime.now(timezone.utc))
    except Exception as exc:
        report={"source":"Webull PaperTrade sandbox","observed_at":datetime.now(timezone.utc).isoformat(),
                "probe_error":type(exc).__name__,"order_authorized":False}
    args.database.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(args.database)) as db,db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("CREATE TABLE IF NOT EXISTS quote_checks(observed_at TEXT PRIMARY KEY,payload TEXT NOT NULL)")
        db.execute("DELETE FROM quote_checks WHERE observed_at < ?",(cutoff(datetime.now(timezone.utc)),))
        db.execute("INSERT INTO quote_checks VALUES (?,?)",(report["observed_at"],json.dumps(report,allow_nan=False)))
    # Raw prices stay in the private local journal.
    print(json.dumps({k:report[k] for k in ("observed_at","all_quotes_fresh_at_receipt","session_check_passed","probe_error","order_authorized") if k in report}))
    for row in [report.get("underlying",{}),*report.get("options",{}).values()]:
        if row:
            print(row["symbol"],row["quote_status"],"age_ms",row["age_ms"],"delay_minutes",row["delay_minutes"])
    print("missing",report.get("missing",[]))
    return int("probe_error" in report or (args.require_core and not report["session_check_passed"]))


if __name__=="__main__":
    raise SystemExit(main())
