"""One bounded FMP source diagnostic, never an admission or order path."""
import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace

FLOAT = 'out_standing_shares'
FIELDS = (FLOAT, 'total_shares', 'neg_market_value', 'market_value',
          'instrument_id', 'currency_code', 'price', 'pre_close',
          'last_trade_time', 'quote_time', 'delay_minutes', 'volume',
          'bid', 'ask', 'bid_size', 'ask_size', 'trading_sessions')


def positive(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() and n > 0 else None
    except (InvalidOperation, ValueError):
        return None


def rows_by_symbol(rows, limit):
    if not isinstance(rows, list) or len(rows) > limit:
        raise ValueError('Unexpected response envelope or size')
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Unexpected row')
        s = row.get('symbol')
        if not isinstance(s, str) or not re.fullmatch(r'[A-Z][A-Z0-9.\-]{0,14}', s) or s in result:
            raise ValueError('Missing or duplicate symbol')
        result[s] = row
    return result


def probe(provider, mode):
    if mode not in ('premarket', 'regular'):
        raise ValueError('Eligible session required')
    ranking = rows_by_symbol(provider.call(
        'FMP ranking diagnostic', provider.screener.list_gainers_losers,
        rank_type='PRE_MARKET' if mode == 'premarket' else 'DAY_1',
        category='US_STOCK', sort_by='CHANGE_RATIO', direction='DESC'), 200)
    selected, rejected = [], Counter()
    for symbol, row in ranking.items():
        p, prior = positive(row.get('price')), positive(row.get('pre_close'))
        if p is None or prior is None or row.get('currency_code') != 'USD' or not row.get('instrument_id'):
            rejected['unknown_input'] += 1
        elif p >= 4 or p < prior * Decimal('1.2'):
            rejected['price_or_gain'] += 1
        else:
            selected.append(symbol)
    # One batch only; diagnostic coverage is not complete candidate coverage.
    batch = selected[:20]
    report = dict(status='snapshot_probe_not_needed' if not batch else 'snapshot_probe_complete',
                  session=mode, ranking_count=len(ranking), ranking_limit_reached=len(ranking) == 200,
                  preliminary_count=len(selected), rejected=dict(rejected), requested=len(batch),
                  not_requested=len(selected)-len(batch), admitted=0, order_authorized=False,
                  float_semantics_verified=False, float_asof_verified=False,
                  real_time_entitlement_verified=False, prior_close_date_verified=False,
                  snapshot_count=0, field_counts={}, candidate_float_counts={})
    if not batch:
        return report
    snapshots = rows_by_symbol(provider.call(
        'FMP snapshot diagnostic', provider.market.get_snapshot, ','.join(batch),
        'US_STOCK', **({'extend_hour_required': True} if mode == 'premarket' else {})), len(batch))
    if not set(snapshots) <= set(batch):
        raise ValueError('Unrequested snapshot')
    field_counts, float_counts, schema = Counter(), Counter(), Counter()
    for symbol, row in snapshots.items():
        if row.get('instrument_id') is None or str(row['instrument_id']) != str(ranking[symbol]['instrument_id']):
            float_counts['identity_unverified'] += 1
            continue
        field_counts.update(k for k in FIELDS if row.get(k) is not None)
        schema.update(k for k in row if isinstance(k, str) and re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]{0,79}', k))
        floating, total = positive(row.get(FLOAT)), positive(row.get('total_shares'))
        if floating is None or floating != floating.to_integral_value():
            float_counts['missing_or_invalid_float'] += 1
        elif total is None or total != total.to_integral_value() or floating > total:
            float_counts['unverified_total_or_inconsistent'] += 1
        else:
            float_counts['within_ceiling_unverified' if floating <= 1000000 else 'above_ceiling_unverified'] += 1
    report.update(snapshot_count=len(snapshots), missing_snapshots=len(batch)-len(snapshots),
                  field_counts=dict(field_counts), schema_key_counts=dict(schema),
                  candidate_float_counts=dict(float_counts))
    return report


def main():
    from midas_core.collector_service import Budget, Provider, session, utcnow
    from midas_core.recovery_lock import exclusive_operation
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    args = parser.parse_args()
    if not args.database.is_file():
        print(json.dumps({'status': 'existing_database_required', 'order_authorized': False}))
        return 2
    try:
        with exclusive_operation(args.database):
            with closing(sqlite3.connect(args.database.resolve().as_uri()+'?mode=rw', uri=True)) as db:
                paused = db.execute("SELECT payload FROM collector_state WHERE name='paused'").fetchone()
                mode = session(utcnow())
                if (paused and json.loads(paused[0])) or mode not in ('premarket', 'regular'):
                    print(json.dumps({'status': 'paused_or_outside_session', 'order_authorized': False}))
                    return 2
                report = probe(Provider(Budget(SimpleNamespace(db=db))), mode)
    except Exception as exc:
        # Never print exception bodies, credentials, raw prices, or provider rows.
        print(json.dumps({'status': 'diagnostic_failed', 'error_type': type(exc).__name__, 'order_authorized': False}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
