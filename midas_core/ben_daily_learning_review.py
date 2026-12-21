"""Ben's daily prospective learning review for Jimmy.

Read only the existing Pi/Ben evidence ledger. No market requests, orders,
model changes, fabricated results, or notification transport.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3

from midas_core.market_learning_bridge import _ordinals
from midas_core.ben_news_learning import daily_news_summary
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

_PATTERN = re.compile(r'lookback=(\d+);window=(\d+);session_gap\.v1:([UDF]+|pooled)')


def _method(key):
    match = _PATTERN.fullmatch(key['method'])
    if not match:
        return key['method']
    lookback, window, pattern = match.groups()
    if (int(window)!=key['window_sessions'] or
            (pattern=='pooled')!=(int(lookback)==0) or
            (pattern!='pooled' and len(pattern)!=int(lookback))):
        raise ValueError('Inconsistent pattern identity')
    return key['method'].rsplit(':',1)[0]


def _mean(values):
    return sum(values)/len(values)


def _summary(db, day, cutoff, provenance):
    ordinal = _ordinals()[day]
    start, close = map(utc, session_hours(day))
    stamp = _iso(cutoff)
    rows = db.execute("""
        SELECT f.id,f.target_at,f.payload,o.payload
        FROM forecasts f LEFT JOIN outcomes o
        ON o.forecast_id=f.id AND o.evaluated_at<=?
        WHERE f.session=? AND f.recorded_at<=?
        ORDER BY f.target_at,f.id
        """,(stamp,ordinal,stamp))
    coverage=dict(issued=0,scored=0,abstained=0,awaiting_target=0,awaiting_data=0,delayed=0)
    groups=defaultdict(lambda:defaultdict(dict))
    actual=defaultdict(dict)
    session_coverage=defaultdict(lambda:dict(issued=0,scored=0,abstained=0,awaiting_target=0,awaiting_data=0,delayed=0))
    has_windows=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_session_windows'").fetchone()
    for ident,target,encoded,outcome in rows:
        saved=json.loads(encoded)
        key=saved['key']
        kind=key['session_kind']
        if kind=='regular':
            bounds=(_iso(start),_iso(close))
        elif kind in ('premarket','afterhours') and has_windows:
            market=json.dumps([key[k] for k in ('instrument','feed','price_basis','session_kind')],
                              sort_keys=True,separators=(',',':'))
            bounds=db.execute('SELECT start_at,end_at FROM learning_session_windows WHERE market=? AND session=?',
                              (market,ordinal)).fetchone()
        else:
            bounds=None
        if (saved['session']!=ordinal or saved['target_at']!=target or not bounds or
                not bounds[0]<=saved['reference_at']<target<=bounds[1]):
            raise ValueError('Forecast outside supported session')
        group=tuple(key[k] for k in ('instrument','feed','price_basis','session_kind',
                                     'horizon_minutes','window_sessions'))
        method=_method(key)
        coverage['issued']+=1
        session_coverage[kind]['issued']+=1
        if outcome is None:
            state='awaiting_target' if target>stamp else 'awaiting_data'
            coverage[state]+=1
            session_coverage[kind][state]+=1
            continue
        row=json.loads(outcome)
        obs=row['target_observation']
        if (row['provenance']!=provenance or row['forecast_id']!=ident or row['forecast']!=saved or
                row['status'] not in ('scored','abstained') or
                tuple(obs['market'])!=group[:4] or obs['session']!=ordinal or obs['event_at']!=target or
                not target<=obs['available_at']<=row['evaluated_at']<=stamp):
            raise ValueError('Outcome lineage, timestamp or provenance mismatch')
        coverage[row['status']]+=1
        session_coverage[kind][row['status']]+=1
        delayed=int(obs['available_at']>target)
        coverage['delayed']+=delayed
        session_coverage[kind]['delayed']+=delayed
        endpoint=(saved['reference_at'],target,saved['reference']['price'],obs['price'])
        previous=actual[group].setdefault(endpoint,row['direction'])
        if previous!=row['direction']:
            raise ValueError('Conflicting observed direction')
        if row['status']=='scored':
            if endpoint in groups[group][method]:
                raise ValueError('Duplicate candidate for matched endpoint')
            groups[group][method][endpoint]=row
    comparisons=[]
    for group,methods in sorted(groups.items()):
        instrument,feed,basis,kind,horizon,window=group
        baseline=f'lookback=0;window={window};session_gap.v1'
        if baseline not in methods:
            continue
        for method,results in sorted(methods.items()):
            if method==baseline:
                continue
            matched=sorted(set(results)&set(methods[baseline]))
            if not matched:
                continue
            pairs=[(methods[baseline][k],results[k]) for k in matched]
            comparisons.append(dict(instrument=instrument,feed=feed,price_basis=basis,
                 session_kind=kind,horizon_minutes=horizon,window_sessions=window,
                 baseline=baseline,candidate=method,matched=len(matched),
                 baseline_brier=_mean([a['brier'] for a,b in pairs]),
                 candidate_brier=_mean([b['brier'] for a,b in pairs]),
                 baseline_magnitude_error_bp=_mean([a['magnitude_error_bp'] for a,b in pairs]),
                 candidate_magnitude_error_bp=_mean([b['magnitude_error_bp'] for a,b in pairs]),
                 evidence_ids=[[a['forecast_id'],b['forecast_id']] for a,b in pairs],
                 status='descriptive_only'))
    # Earlier-day outcomes newly evaluated today are not today's predictions.
    midnight=datetime.combine(day,time.min,ET)
    prior=db.execute("""
        SELECT COUNT(*) FROM outcomes o JOIN forecasts f ON f.id=o.forecast_id
        WHERE f.session<? AND o.evaluated_at>=? AND o.evaluated_at<=?
        """,(ordinal,_iso(midnight),stamp)).fetchone()[0]
    latest_close=_iso(close)
    if has_windows:
        latest=db.execute('SELECT MAX(end_at) FROM learning_session_windows WHERE session=?',(ordinal,)).fetchone()[0]
        if latest:
            latest_close=max(latest_close,latest)
    return coverage,comparisons,prior,dict(session_coverage),latest_close


def review(path, day, *, as_of=None, clock=None):
    """Point-in-time, read-only review of one verified exchange date across recorded sessions.

    Historical review cutoffs must not include later arrivals. Production uses
    the actual clock; clock injection is only for controlled tests.
    """
    now=utc((clock or (lambda:datetime.now(timezone.utc)))())
    cutoff=utc(as_of) if as_of is not None else now
    if type(day) is not date or session_hours(day) is None:
        raise ValueError('Expected verified exchange-session date')
    if cutoff>now or cutoff.astimezone(ET).date()!=day:
        raise ValueError('Review cutoff must be on requested day and not in future')
    source=Path(path).resolve(strict=True)
    db=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=15)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        metadata=db.execute("SELECT value FROM metadata WHERE name='provenance'").fetchone()
        provenance=metadata[0] if metadata else None
        if provenance not in ('forward_observation','synthetic'):
            raise ValueError('Unknown evidence provenance')
        coverage,comparisons,prior,session_coverage,latest_close=_summary(db,day,cutoff,provenance)
        news=daily_news_summary(db,day,cutoff)
    finally:
        db.close()
    status='session_in_progress' if _iso(cutoff)<latest_close else 'end_of_recorded_sessions'
    if not coverage['issued']:
        lesson='No prospective forecasts recorded; no directional lesson established.'
        next_step='Verify continuous capture and prospective prediction at the next eligible session.'
    elif not coverage['scored']:
        lesson='No probability-bearing forecast has a scored outcome yet; insufficient evidence to judge predictive quality.'
        next_step='Continue collecting exact outcomes and building sample support; resolve missing endpoints when available.'
    else:
        lesson=(f"{coverage['scored']} forecasts scored; "
                f"{coverage['abstained']} matured abstentions supplied learning evidence. "
                "Observed results are not independent proof of predictive advantage.")
        next_step='Continue the same exploratory candidates and evaluate matched outcomes on new sessions; no strategy change established.'
    lines=['Ben — What did we learn?',lesson]
    if session_coverage:
        lines.append('Forecast coverage: '+', '.join(f"{k} {v['issued']}" for k,v in sorted(session_coverage.items()))+'.')
    if coverage['awaiting_data'] or coverage['awaiting_target']:
        lines.append(f"Unresolved: {coverage['awaiting_data']} due but missing, {coverage['awaiting_target']} not yet due.")
    if coverage['delayed']:
        lines.append(f"{coverage['delayed']} delayed outcomes were evaluable.")
    if prior:
        lines.append(f"{prior} earlier-session outcomes were evaluated today (separate from today's forecasts).")
    # Prefer coverage, not the best score, when selecting concise review examples.
    for c in sorted(comparisons,key=lambda v:(-v['matched'],v['instrument'],v['candidate']))[:2]:
        candidate=c['candidate'].split(';')[0]
        lines.append(f"{c['instrument']} {c['session_kind']} {c['horizon_minutes']}m {candidate}: matched Brier "
                     f"{c['candidate_brier']:.3f} vs pooled {c['baseline_brier']:.3f} "
                     f"({c['matched']} matched endpoints; lower is better, descriptive only).")
    if coverage['scored'] and not comparisons:
        lines.append('No matched scored baseline/candidate comparison yet.')
    if news is not None:
        lines.append(f"News research: {news['completed']} matched story/instrument windows, {news['pending']} unresolved; "
                     f"{news['up']} up, {news['down']} down, {news['unchanged']} unchanged. Descriptive only; no causal impact established.")
        if news['prior_completed']:
            lines.append(f"{news['prior_completed']} earlier-day news windows evaluated today.")
    else:
        lines.append('News research evidence unavailable.')
    lines.append('Next session: '+next_step)
    if provenance=='synthetic':
        lines.insert(0,'TEST ONLY — SYNTHETIC EVIDENCE')
    return dict(day=day.isoformat(),as_of=_iso(cutoff),provenance=provenance,status=status,
                coverage=coverage,session_coverage=session_coverage,comparisons=comparisons,prior_session_grades_received_today=prior,
                lesson=lesson,next_session=next_step,news_research=news,report='\n'.join(lines),
                rule_changes_applied=False,profit_evaluated=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,required=True)
    parser.add_argument('--day',type=date.fromisoformat,required=True)
    parser.add_argument('--as-of',type=datetime.fromisoformat)
    args=parser.parse_args()
    print(json.dumps(review(args.ledger,args.day,as_of=args.as_of),allow_nan=False))


if __name__=='__main__':
    main()
