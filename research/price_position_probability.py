"""Offline recent range and bar-based session VWAP probability comparison."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from research.early_spy_evaluation import sessions
from research.probability_baseline import HORIZONS, LOOKBACK
from research.magnitude_probability import rows, group
from research.sequence_probability import stats, add, estimate, interval

MODELS = ('pooled', 'magnitude', 'clock_magnitude', 'range', 'vwap', 'range_vwap')
WINDOW = 20


def records(bars, h):
    b = np.asarray(bars, dtype=float)
    if (b.ndim != 2 or b.shape[1] != 5 or not np.all(np.isfinite(b) & (b > 0))):
        raise ValueError('Invalid OHLCV')
    o, high, low, c, v = b.T
    if np.any(low > np.minimum(o,c)) or np.any(high < np.maximum(o,c)):
        raise ValueError('Invalid price range')
    if len(c) < WINDOW:
        return
    win = np.lib.stride_tricks.sliding_window_view
    hi, lo = win(high,WINDOW).max(1), win(low,WINDOW).min(1)
    width = hi-lo
    pos = np.divide(c[WINDOW-1:]-lo,width,out=np.full(len(width),.5),where=width>0)
    vwap = np.cumsum((high+low+c)/3*v)/np.cumsum(v)
    displacement = 10000*(c/vwap-1)
    for end, (_, feature, outcome) in enumerate(rows(c,h), LOOKBACK):
        if end >= WINDOW-1:
            yield (end+1)//30, feature, float(pos[end-WINDOW+1]), float(displacement[end]), outcome


def keys(clock, mag, pos, vwap, edges, ve):
    m = group(mag, edges)
    p = int(np.searchsorted([1/3,2/3],pos,side='right'))
    v = int(np.searchsorted(ve,vwap,side='right'))
    return m, (clock,m), p, v, (p,v)


def fit_horizon(days,h):
    rec = [r for _,b in days for r in records(b,h)]
    if not rec:
        raise ValueError('No training rows')
    edges = np.quantile([m for _,m,_,_,_ in rec],[1/3,2/3],axis=0).T
    ve = np.quantile([v for _,_,_,v,_ in rec],[1/3,2/3])
    pool = stats()
    maps = [defaultdict(stats) for _ in MODELS[1:]]
    for clock,m,p,v,outcome in rec:
        add(pool,outcome)
        for mapping,key in zip(maps,keys(clock,m,p,v,edges,ve)):
            add(mapping[key],outcome)
    assert all(sum(a[0].sum() for a in m.values()) == pool[0].sum() for m in maps)
    base = estimate(pool)
    return edges,ve,base,[{k:estimate(a,pool) for k,a in m.items()} for m in maps]


def run(days):
    if len(days)!=96 or [d for d,_ in days]!=sorted(set(d for d,_ in days)):
        raise ValueError('Expected 96 ordered distinct sessions')
    train,test=days[:64],days[64:]
    n=len(MODELS)
    results=[]
    for h in HORIZONS:
        edges,ve,base,maps=fit_horizon(train,h)
        daily=[]
        for _,b in test:
            a=np.zeros(2*n+1)
            for clock,m,p,v,outcome in records(b,h):
                y=np.array([outcome>0,outcome<0,outcome==0])
                fs=[base]+[m.get(k,base) for m,k in zip(maps,keys(clock,m,p,v,edges,ve))]
                for j,f in enumerate(fs):
                    a[j]+=np.sum((f['probability']-y)**2)
                    a[j+n]+=abs(f['mean_abs_bp']-abs(outcome))
                a[-1]+=1
            daily.append(a)
        a=np.array(daily)
        means=a.sum(axis=0)[:-1]/a[:,-1].sum()
        diffs=np.column_stack([a[:,n-1]-a[:,i] for i in range(n-1)]+[a[:,2*n-1]-a[:,i] for i in range(n,2*n-1)]+[a[:,-1]])
        results.append(dict(horizon=h,matched=int(a[:,-1].sum()),brier=means[:n].tolist(),magnitude_mae=means[n:].tolist(),joint_paired_ci=interval(diffs),vwap_edges=ve.tolist(),groups=[len(m) for m in maps]))
    return dict(model_order=MODELS,primary_horizon=15,results=results)


if __name__=='__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]),include_ohlcv=True)),indent=2))
