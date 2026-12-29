"""Read-only audit of existing Cronkite/Ben descriptive news windows.

These are price reactions after detection, not news-attributable effects,
forecasts, fills, or evidence of incremental predictive value.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
from midas_core.session_calendar import ET


def instant(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Missing timezone')
    return result


def summarize(rows):
    counts = Counter(); windows = {}; sources = Counter(); statuses = Counter()
    for row in rows:
        counts['probes'] += 1
        if not row['result']:
            counts['unresolved'] += 1
            continue
        reference, target, result = (json.loads(row[k]) for k in ('reference', 'target', 'result'))
        if result['status'] != 'descriptive_only':
            raise ValueError('Unexpected result scope')
        ref, end = instant(row['reference_at']), instant(row['target_at'])
        if not (ref < end and instant(reference['event_at']) == ref
                and instant(target['event_at']) == end
                and reference['market'] == target['market']
                and reference['session'] == target['session']
                and max(instant(reference['available_at']), instant(target['available_at'])) <= instant(row['evaluated_at'])):
            raise ValueError('Invalid endpoint lineage')
        change = (Decimal(target['price']) / Decimal(reference['price']) - 1) * 10000
        if abs(change - Decimal(result['observed_return_bp'])) > Decimal('1e-20'):
            raise ValueError('Stored return mismatch')
        direction = 'up' if change > 0 else 'down' if change < 0 else 'unchanged'
        if direction != result['direction']:
            raise ValueError('Stored direction mismatch')
        counts['completed'] += 1
        # Backfilled windows are descriptive history, never prospective evidence.
        if not (instant(row['seen_at']) <= instant(row['ingested_at'])
                <= instant(row['scheduled_at']) < ref):
            counts['completed_not_prospectively_scheduled'] += 1
            continue
        counts['prospectively_scheduled_completed'] += 1
        news = json.loads(row['news'])
        sources[news['source']] += 1; statuses[news['status']] += 1
        key = (reference['observation_id'], target['observation_id'])
        record = dict(day=ref.astimezone(ET).date().isoformat(), kind=row['kind'],
                      start=ref.isoformat(), end=end.isoformat(), return_bp=float(change),
                      direction=direction, market=reference['market'])
        if key in windows and windows[key] != record:
            raise ValueError('Conflicting common window')
        windows[key] = record
    unique = sorted(windows.values(), key=lambda r: (r['day'], r['kind'], r['start']))
    groups = defaultdict(list)
    for r in unique:
        groups[(r['day'], r['kind'], tuple(r['market']))].append(r)
    clusters = 0
    for records in groups.values():
        end = None
        for r in records:
            if end is None or instant(r['start']) > end:
                clusters += 1
            end = max(end or instant(r['end']), instant(r['end']))
    n = len(unique)
    return dict(counts=dict(counts), unique_endpoint_windows=n,
                overlapping_window_clusters=clusters, days=sorted({r['day'] for r in unique}),
                source_probe_counts=dict(sources), credibility_label_probe_counts=dict(statuses),
                directions=dict(Counter(r['direction'] for r in unique)),
                mean_return_bp=sum(r['return_bp'] for r in unique)/n if n else None,
                mean_absolute_return_bp=sum(abs(r['return_bp']) for r in unique)/n if n else None,
                windows=unique, no_event_controls_verified=False, news_causal_effect=False,
                predictive_improvement_verified=False, adaptive_change='none')


def evaluate(source, cutoff):
    with closing(sqlite3.connect(Path(source).resolve().as_uri()+'?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute('''SELECT p.*,n.seen_at,n.ingested_at,n.payload AS news
            FROM news_probes p JOIN news_observations n ON n.id=p.news_id
            WHERE p.scheduled_at<? ORDER BY p.reference_at,p.id''', (cutoff,))]
    for row in rows:
        if row['evaluated_at'] and instant(row['evaluated_at']) >= instant(cutoff):
            for field in ('evaluated_at', 'result', 'reference', 'target'):
                row[field] = None
    evidence = json.dumps(rows, sort_keys=True).encode()
    return dict(version='news-window-audit.v1', cutoff=cutoff,
                evidence_sha256=hashlib.sha256(evidence).hexdigest(), **summarize(rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path); parser.add_argument('output', type=Path)
    parser.add_argument('--cutoff', required=True)
    args = parser.parse_args(); result = evaluate(args.source, args.cutoff)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k != 'windows'}))
