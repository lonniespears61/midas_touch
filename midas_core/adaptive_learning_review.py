"""Read-only cross-window review of the existing adaptive Pi/Ben forecasts.

Compare all requested candidates on one common scored endpoint population.
No model promotion, provider requests, new evidence store or order calls.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from statistics import mean

from midas_core.ben_daily_learning_review import _PATTERN, _method
from midas_core.market_learning_bridge import ADAPTIVE_CANDIDATES, _ordinals
from midas_core.persistent_probability_learning import _forecast
from midas_core.probability_learning import score_forecast
from midas_core.probability_replay import HORIZONS
from midas_core.prospective_outcome_ledger import _iso, _json
from midas_core.pythagoras import utc
from midas_core.session_calendar import session_hours

MINUTE=timedelta(minutes=1)
DIRECTIONS=('up','down','unchanged')


def _plan(first,last,horizon,candidates,now):
    if type(first) is not date or type(last) is not date or not 0<=(last-first).days<=183:
        raise ValueError('Expected bounded ordered review dates')
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError('Unsupported horizon')
    profiles=tuple(candidates)
    if (not 2<=len(profiles)<=64 or len(set(profiles))!=len(profiles)
            or any(len(c)!=2 or any(type(x) is not int for x in c)
                   or not 0<=c[0]<=60 or not 1<=c[1]<=90 for c in profiles)
            or not any(c[0]==0 for c in profiles)):
        raise ValueError('Expected distinct bounded candidates including pooled baseline')
    slots={}
    warmup=max(1,max(c[0] for c in profiles))+1
    for i in range((last-first).days+1):
        day=first+timedelta(days=i)
        bounds=session_hours(day)
        if not bounds:
            continue
        opening,closing=map(utc,bounds)
        ref=opening+warmup*MINUTE
        while ref+horizon*MINUTE<=min(closing,now):
            slots[(_ordinals()[day],_iso(ref+horizon*MINUTE))]=_iso(ref)
            ref+=MINUTE
    return profiles,slots


def _bin(p):
    return min(4,int(5*p))


def _calibration(rows):
    # Fixed bins; include empty bins and actual frequencies. This is descriptive
    # reliability, not an independently validated probability transformation.
    bins={d:[dict(n=0,probability_sum=0.,actual_sum=0) for _ in range(5)]
          for d in DIRECTIONS}
    by_day=defaultdict(list)
    for session,forecast,grade in rows:
        by_day[session].append(grade['brier'])
        for d,p in zip(DIRECTIONS,forecast['probabilities']):
            b=bins[d][_bin(p)]
            b['n']+=1
            b['probability_sum']+=p
            b['actual_sum']+=int(grade['direction']==d)
    reliability={}
    for d,items in bins.items():
        result=[]
        for i,b in enumerate(items):
            n=b['n']
            result.append(dict(lower=i/5,upper=(i+1)/5,n=n,
                mean_probability=b['probability_sum']/n if n else None,
                observed_frequency=b['actual_sum']/n if n else None))
        reliability[d]=result
    return dict(matched=len(rows),matched_days=len(by_day),
                brier=mean(g['brier'] for _,_,g in rows) if rows else None,
                day_equal_brier=mean(mean(v) for v in by_day.values()) if rows else None,
                magnitude_mae_bp=mean(g['magnitude_error_bp'] for _,_,g in rows) if rows else None,
                calibration=reliability,
                directional_accuracy=mean(int(
                    f['probabilities'].count(max(f['probabilities']))==1 and
                    DIRECTIONS[f['probabilities'].index(max(f['probabilities']))]==g['direction'])
                    for _,f,g in rows) if rows else None)


def review(path, *, first, last, instrument, feed, price_basis, horizon=15,
           candidates=None, as_of=None, clock=None):
    """Review an explicitly named regular-session market and fixed candidate set.

    Read a consistent database snapshot. Count all matured calendar slots,
    including missing captures, incomplete candidate sets and abstentions.
    Require identical forecast evidence and decision/commit clocks; older
    independently issued predictions cannot be passed off as an atomic cohort.
    """
    now=utc((clock or (lambda:datetime.now(timezone.utc)))())
    cutoff=utc(as_of) if as_of is not None else now
    if cutoff>now:
        raise ValueError('Cannot review future evidence')
    market=(instrument,feed,price_basis,'regular')
    if not all(isinstance(x,str) and x.strip() for x in market):
        raise ValueError('Explicit market identity required')
    if candidates is None:
        candidates=tuple((lookback,window) for lookback,window,h in ADAPTIVE_CANDIDATES)
    profiles,slots=_plan(first,last,horizon,candidates,cutoff)
    baseline=min(c for c in profiles if c[0]==0)
    stamp=_iso(cutoff)
    source=Path(path).resolve(strict=True)
    db=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=15)
    cohorts=defaultdict(dict)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        provenance_row=db.execute("SELECT value FROM metadata WHERE name='provenance'").fetchone()
        provenance=provenance_row[0] if provenance_row else None
        if provenance not in ('forward_observation','synthetic'):
            raise ValueError('Unknown evidence provenance')
        if slots:
            for session,target,ident,recorded,payload,encoded in db.execute("""
                SELECT f.session,f.target_at,f.id,f.recorded_at,f.payload,o.payload
                FROM forecasts f LEFT JOIN outcomes o ON o.forecast_id=f.id AND o.evaluated_at<=?
                WHERE f.market=? AND f.session BETWEEN ? AND ?
                    AND f.target_at<=? AND f.recorded_at<=?
                ORDER BY f.session,f.target_at,f.id
                """,(stamp,_json(market),min(s[0] for s in slots),max(s[0] for s in slots),stamp,stamp)):
                slot=(session,target)
                if slot not in slots:
                    continue
                f=json.loads(payload)
                key=f['key']
                match=_PATTERN.fullmatch(key['method'])
                if match is None or key['horizon_minutes']!=horizon:
                    continue
                profile=(int(match.group(1)),int(match.group(2)))
                if profile not in profiles:
                    continue
                _method(key)  # existing versioned pattern identity validation
                if (f['session']!=session or f['target_at']!=target or
                    f['reference_at']!=slots[slot] or
                    not f['reference_at']<=f['reference']['available_at']<=f['decision_at']<=recorded<target or
                    tuple(f['reference']['market'])!=market or f['reference']['session']!=session or
                    f['reference']['event_at']!=f['reference_at']):
                    raise ValueError('Incompatible forecast reference or clock')
                if profile in cohorts[slot]:
                    raise ValueError('Duplicate candidate for one planned slot; reconcile')
                grade=json.loads(encoded) if encoded else None
                if grade:
                    obs=grade['target_observation']
                    if (grade['provenance']!=provenance or grade['forecast_id']!=ident or grade['forecast']!=f
                        or grade['recorded_at']!=recorded or tuple(obs['market'])!=market
                        or obs['session']!=session or obs['event_at']!=target
                        or not target<=obs['available_at']<=grade['evaluated_at']<=stamp):
                        raise ValueError('Outcome lineage or clock mismatch')
                    computed=score_forecast(_forecast(f),grade['observed_return_bp'])
                    if any(grade.get(k)!=v for k,v in computed.items()):
                        raise ValueError('Outcome score differs from shared Ben scoring')
                cohorts[slot][profile]=(f,recorded,grade)
    finally:
        db.close()
    coverage=dict(planned=len(slots),missing=0,incomplete=0,incompatible=0,
                  pending=0,abstained=0,matched=0)
    matched={c:[] for c in profiles}
    for slot in slots:
        rows=cohorts.get(slot,{})
        if not rows:
            coverage['missing']+=1
            continue
        if set(rows)!=set(profiles):
            coverage['incomplete']+=1
            continue
        evidence={_json([f['reference'],f['decision_at'],recorded]) for f,recorded,g in rows.values()}
        if len(evidence)!=1:
            coverage['incompatible']+=1
            continue
        if any(g is None for f,r,g in rows.values()):
            coverage['pending']+=1
            continue
        targets={_json([g['target_observation'],g['observed_return_bp']]) for f,r,g in rows.values()}
        if len(targets)!=1:
            raise ValueError('Conflicting outcome for common endpoint')
        if any(g['status']=='abstained' for f,r,g in rows.values()):
            coverage['abstained']+=1
            continue
        coverage['matched']+=1
        for c,(f,r,g) in rows.items():
            matched[c].append((slot[0],f,g))
    reports=[]
    base=_calibration(matched[baseline])
    for c in profiles:
        metrics=_calibration(matched[c])
        metrics.update(lookback=c[0],window_sessions=c[1],
            day_equal_brier_improvement=(base['day_equal_brier']-metrics['day_equal_brier']
                if metrics['matched'] else None))
        reports.append(metrics)
    return dict(provenance=provenance,market=market,first=first.isoformat(),last=last.isoformat(),
        as_of=stamp,horizon_minutes=horizon,baseline=baseline,coverage=coverage,
        matched_coverage=coverage['matched']/coverage['planned'] if coverage['planned'] else None,
        candidates=reports,independently_validated=False,model_selected=False,
        order_authorized=False,continue_learning=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,required=True)
    parser.add_argument('--first',type=date.fromisoformat,required=True)
    parser.add_argument('--last',type=date.fromisoformat,required=True)
    parser.add_argument('--instrument',default='SPY')
    parser.add_argument('--feed',required=True)
    parser.add_argument('--price-basis',required=True)
    parser.add_argument('--horizon',type=int,default=15)
    parser.add_argument('--candidate',action='append',help='lookback,window_sessions')
    parser.add_argument('--as-of',type=datetime.fromisoformat)
    args=parser.parse_args()
    profiles=tuple(tuple(map(int,c.split(','))) for c in args.candidate) if args.candidate else None
    print(json.dumps(review(args.ledger,first=args.first,last=args.last,instrument=args.instrument,
        feed=args.feed,price_basis=args.price_basis,horizon=args.horizon,
        candidates=profiles,as_of=args.as_of),allow_nan=False))


if __name__=='__main__':
    main()
