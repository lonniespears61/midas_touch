"""Independent, sandbox-only Webull observations; no order methods or activation."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import os
from pathlib import Path
import re
import sqlite3
from time import sleep

FIELDS = ('symbol', 'price', 'bid', 'ask', 'bid_size', 'ask_size', 'quote_time',
          'last_trade_time', 'volume', 'delay_minutes', 'trading_sessions',
          'open', 'high', 'low', 'close', 'pre_close')
CATEGORIES = ('US_ETF', 'US_STOCK', 'US_OPTION')
STOCK = re.compile(r'[A-Z][A-Z0-9.\-]{0,14}', re.ASCII)
OPTION = re.compile(r'[A-Z][A-Z0-9.]{0,5}\d{6}[CP]\d{8}', re.ASCII)


def stamp(t):
    if t.utcoffset() is None:
        raise ValueError('Aware clock required')
    return t.astimezone(timezone.utc).isoformat(timespec='microseconds')


def valid_symbol(symbol, category):
    return (category in CATEGORIES and isinstance(symbol, str) and
            bool((OPTION if category == 'US_OPTION' else STOCK).fullmatch(symbol)))


def observations(rows, requested):
    """Retain raw market fields only, with no inferred delay or timestamp."""
    if not isinstance(rows, list):
        raise ValueError('Expected snapshot rows')
    out = {}
    for row in rows:
        if not isinstance(row, dict) or row.get('symbol') not in requested or row['symbol'] in out:
            raise ValueError('Unexpected or duplicate snapshot identity')
        out[row['symbol']] = {key: row.get(key) for key in FIELDS}
    return out


def sample_options(row, day):
    """Diagnostic near-money candidates only; returned symbol confirms existence."""
    if row is None or type(row.get('delay_minutes')) is not int or row['delay_minutes'] != 0:
        return ()
    try:
        p = Decimal(str(row.get('price')))
        if not p.is_finite() or not 0 < p < 100000:
            return ()
        strike = int(p.quantize(Decimal('1'), rounding=ROUND_HALF_UP))*1000
        return tuple('SPY'+day.strftime('%y%m%d')+r+f'{strike:08d}' for r in 'CP') if strike else ()
    except (InvalidOperation, ValueError):
        return ()


class Journal:
    """A separate private local SQLite archive. Never modifies existing journals."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.execute('CREATE TABLE IF NOT EXISTS captures (received TEXT NOT NULL, category TEXT NOT NULL, symbol TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(received,category,symbol,kind))')

    def record(self, received, category, symbol, kind, status, payload):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO captures VALUES (?,?,?,?,?,?)', (stamp(received),category,symbol,kind,status,json.dumps(payload,allow_nan=False)))

    def prune(self, boundary):
        with self.db:
            self.db.execute('DELETE FROM captures WHERE received < ?', (stamp(boundary),))

    def close(self):
        self.db.close()


def collect(journal, targets, snapshot, history, acquire, clock, option_day=None):
    """One bounded pass; missing/delayed data remain explicit, never imputed."""
    universe = {('US_ETF','SPY'), *targets}
    if any(not valid_symbol(s,c) for c,s in universe):
        raise ValueError('Invalid instrument identity')
    by_category = defaultdict(set)
    for category,symbol in universe:
        by_category[category].add(symbol)
    captured = missing = 0
    spy = None
    for category in CATEGORIES:
        if category == 'US_OPTION' and option_day is not None:
            by_category[category].update(sample_options(spy, option_day))
        symbols = sorted(by_category[category])
        for i in range(0,len(symbols),20):
            batch = symbols[i:i+20]
            found = {}
            reason = 'budget_exhausted'
            if acquire():
                try:
                    found = observations(snapshot(category, ','.join(batch)), batch)
                    reason = 'missing_symbol'
                except Exception:
                    reason = 'snapshot_failed'
            received = clock()
            for symbol in batch:
                row = found.get(symbol)
                if row is None:
                    missing += 1
                    journal.record(received,category,symbol,'snapshot',reason,{})
                    continue
                captured += 1
                # Captured is not proof of real-time entitlement or validity.
                journal.record(received,category,symbol,'snapshot','received_unverified',row)
                if category == 'US_ETF' and symbol == 'SPY':
                    spy = row
    # Existing bulk history endpoint, not fabricated bars from snapshot prices.
    # Limit the first collector to SPY's bar history; other targets have snapshots.
    if acquire():
        try:
            raw = history('SPY','US_ETF')
            # Preserve only the expected market history shape, not account or SDK metadata.
            # SDK 3.x delegates history to the batch endpoint, which wraps
            # per-symbol groups in a top-level result list.
            groups = raw.get('result') if isinstance(raw,dict) and 'symbol' not in raw else raw
            groups = groups if isinstance(groups,list) else [groups]
            if len(groups)!=1 or not isinstance(groups[0],dict) or groups[0].get('symbol')!='SPY' or not isinstance(groups[0].get('result'),list):
                raise ValueError('Unverified SPY history')
            g = groups[0]
            rows = [{k:b.get(k) for k in ('time','open','high','low','close','volume','trading_sessions')} for b in g['result']]
            journal.record(clock(),'US_ETF','SPY','history','received_unverified',{'delay_minutes':g.get('delay_minutes'),'bars':rows})
        except Exception:
            journal.record(clock(),'US_ETF','SPY','history','history_failed',{})
    else:
        journal.record(clock(),'US_ETF','SPY','history','budget_exhausted',{})
    return {'snapshots_received':captured,'snapshots_missing':missing,'order_authorized':False}


def targets_from_positions(rows, exact_option):
    """Only broker-identified instruments; unknown types are counted, not guessed."""
    targets = set()
    unknown = 0
    for row in rows:
        typ = row.get('instrument_type')
        category = 'US_OPTION' if typ == 'OPTION' else 'US_ETF' if typ == 'ETF' or (typ in ('EQUITY','STOCK') and row.get('symbol') == 'SPY') else 'US_STOCK' if typ in ('EQUITY','STOCK') else None
        symbol = exact_option(row) if typ == 'OPTION' else row.get('symbol')
        if valid_symbol(symbol,category):
            targets.add((category,symbol))
        else:
            unknown += 1
    return targets,unknown


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--account-class',help='Select one unique sandbox account class; mutually exclusive with WEBULL_ACCOUNT_ID')
    parser.add_argument('--targets',type=Path,help='Private JSON list of [category, symbol] pairs from verified scanner/contract inventory; not an order list')
    parser.add_argument('--run',action='store_true',help='Foreground minute collection during verified equity session days, premarket and regular hours')
    args=parser.parse_args()
    from datetime import time
    from midas_core.webull_paper import create_trade_client, select_paper_account, read_position_rows, paper_request
    from midas_core.webull_position_observation import _contract_id
    from midas_core.archive_runtime import RequestBudget
    from midas_core.market_archive import cutoff
    from midas_core.session_calendar import ET, session_hours
    from webull.data.quotes.market_data import MarketData
    from webull.data.quotes.option_market_data import OptionMarketData
    clock=lambda:datetime.now(timezone.utc)
    args.database.parent.mkdir(parents=True,exist_ok=True)
    journal=Journal(args.database)
    try:
        client=create_trade_client(os.getenv('WEBULL_APP_KEY'),os.getenv('WEBULL_APP_SECRET'))
        account=select_paper_account(client,os.getenv('WEBULL_ACCOUNT_ID'),account_class=args.account_class)
        market=MarketData(client.account_v2.client)
        options=OptionMarketData(client.account_v2.client)
        budget=RequestBudget()
        def snapshot(category,symbols):
            api=options.get_option_snapshot if category=='US_OPTION' else market.get_snapshot
            if category != 'US_OPTION' and premarket:
                return paper_request('extended-hours snapshot',api,symbols,category,extend_hour_required=True)
            return paper_request('evidence snapshot',api,symbols,category)
        def history(symbol,category):
            return paper_request('evidence history',market.get_history_bar,symbol,category,'M1')
        while True:
            now=clock(); local=now.astimezone(ET); bounds=session_hours(local.date())
            core=bool(bounds and bounds[0]<=local<bounds[1])
            premarket=bool(bounds and time(4)<=local.time()<time(9,30))
            if not args.run or core or premarket:
                journal.prune(datetime.fromisoformat(cutoff(now)))
                if not budget.acquire():
                    raise RuntimeError('Account read budget exhausted')
                rows=read_position_rows(client,account['account_id'])
                targets,unknown=targets_from_positions(rows,_contract_id)
                targets_available=bool(args.targets and args.targets.is_file())
                if targets_available:
                    incoming=json.loads(args.targets.read_text(encoding='utf-8'))
                    if not isinstance(incoming,list) or any(not isinstance(x,list) or len(x)!=2 or not valid_symbol(x[1],x[0]) for x in incoming):
                        raise ValueError('Invalid target inventory')
                    targets.update(tuple(x) for x in incoming)
                report=collect(journal,targets,snapshot,history,budget.acquire,clock,local.date() if core else None)
                print(json.dumps(dict(report,unsupported_holdings=unknown,targets_file_available=targets_available,observed_at=stamp(clock()))),flush=True)
            if not args.run:
                break
            sleep(60)
    finally:
        journal.close()


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        # Do not dump provider errors, account identifiers, or credentials.
        print(json.dumps({'status':'collection_stopped','error':type(exc).__name__,'order_authorized':False}),flush=True)
        raise SystemExit(1)
