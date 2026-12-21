"""Relative volume and price magnitude; fixed offline research comparison."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
from research.early_spy_evaluation import sessions
from research.probability_baseline import HORIZONS, LOOKBACK
from research.magnitude_probability import rows, group
from research.sequence_probability import stats, add, estimate, interval

MODELS = ('pooled', 'magnitude', 'clock', 'clock_magnitude', 'volume', 'volume_magnitude')


def volume_sums(volumes):
    v = np.asarray(volumes, dtype=float)
    if v.ndim != 1 or not np.all(np.isfinite(v) & (v > 0)):
        raise ValueError('Invalid volumes')
    if len(v) < LOOKBACK:
        return np.empty(0)
    return np.lib.stride_tricks.sliding_window_view(v, LOOKBACK).sum(axis=1)


def volume_reference(days):
    by_end = defaultdict(list)
    for _, c, v in days:
        if len(c) != len(v):
            raise ValueError('Mismatched price and volume')
        for end, total in enumerate(volume_sums(v), LOOKBACK-1):
            by_end[end].append(total)
    return {end: float(np.median(totals)) for end, totals in by_end.items()}


def records(closes, volumes, h, reference):
    if len(closes) != len(volumes):
        raise ValueError('Mismatched price and volume')
    sums = volume_sums(volumes)
    for end, (_, feature, value) in enumerate(rows(closes, h), LOOKBACK):
        # First regular close is 09:31; no future volumes in the numerator.
        rel = sums[end-LOOKBACK+1]/reference[end]
        yield (end+1)//30, feature, float(rel), value


def keys(clock, price, rel, edges, volume_edges):
    m = group(price, edges)
    v = int(np.searchsorted(volume_edges, rel, side='right'))
    return (m, clock, (clock, m), v, (v, m))


def fit_horizon(days, h, reference):
    rec = [r for _,c,v in days for r in records(c,v,h,reference)]
    if not rec:
        raise ValueError('No training rows')
    edges = np.quantile([p for _,p,_,_ in rec], [1/3,2/3],axis=0).T
    ve = np.quantile([v for _,_,v,_ in rec],[1/3,2/3])
    pool = stats()
    maps = [defaultdict(stats) for _ in MODELS[1:]]
    for clock,p,v,outcome in rec:
        add(pool,outcome)
        for mapping,key in zip(maps,keys(clock,p,v,edges,ve)):
            add(mapping[key],outcome)
    assert all(sum(a[0].sum() for a in m.values()) == pool[0].sum() for m in maps)
    base = estimate(pool)
    return edges, ve, base, [{k:estimate(a,pool) for k,a in m.items()} for m in maps]


def run(days):
    if len(days)!=96 or [d for d,_,_ in days] != sorted(set(d for d,_,_ in days)):
        raise ValueError('Expected 96 ordered distinct sessions')
    train,test=days[:64],days[64:]
    ref=volume_reference(train)
    n=len(MODELS)
    results=[]
    for h in HORIZONS:
        edges,ve,base,maps=fit_horizon(train,h,ref)
        daily=[]
        for _,c,v in test:
            a=np.zeros(2*n+1)
            for clock,p,rel,outcome in records(c,v,h,ref):
                y=np.array([outcome>0,outcome<0,outcome==0])
                fs=[base]+[m.get(k,base) for m,k in zip(maps,keys(clock,p,rel,edges,ve))]
                for j,f in enumerate(fs):
                    a[j]+=np.sum((f['probability']-y)**2)
                    a[j+n]+=abs(f['mean_abs_bp']-abs(outcome))
                a[-1]+=1
            daily.append(a)
        a=np.array(daily)
        means=a.sum(axis=0)[:-1]/a[:,-1].sum()
        diffs=np.column_stack([a[:,n-1]-a[:,i] for i in range(n-1)]+[a[:,2*n-1]-a[:,i] for i in range(n,2*n-1)]+[a[:,-1]])
        results.append(dict(horizon=h,matched=int(a[:,-1].sum()),brier=means[:n].tolist(),magnitude_mae=means[n:].tolist(),joint_paired_ci=interval(diffs),volume_edges=ve.tolist(),groups=[len(m) for m in maps]))
    return dict(model_order=MODELS, primary_horizon=15, results=results)


if __name__=='__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]),include_volume=True)),indent=2))
