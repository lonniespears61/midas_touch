"""Offline magnitude-only candidate, using frozen training tertiles."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
from research.early_spy_evaluation import sessions
from research.probability_baseline import HORIZONS, LOOKBACK, forward
from research.sequence_probability import stats, add, estimate, interval


def rows(closes, h):
    c = np.asarray(closes, dtype=float)
    if c.ndim != 1 or not np.all(np.isfinite(c) & (c > 0)):
        raise ValueError('Invalid closes')
    if type(h) is not int or h not in HORIZONS:
        raise ValueError('Unsupported horizon')
    if len(c) <= LOOKBACK + h:
        return
    windows = np.lib.stride_tricks.sliding_window_view(forward(c, 1), LOOKBACK)
    for w, net, v in zip(windows, forward(c, LOOKBACK), forward(c, h)[LOOKBACK:]):
        key = tuple(int(np.count_nonzero(np.sign(w) == s)) for s in (1,-1,0))
        yield key, (float(net), float(np.abs(w).sum())), float(v)


def group(feature, edges):
    return tuple(int(np.searchsorted(e, f, side='right')) for f, e in zip(feature, edges))


def fit_horizon(days, h):
    records = [r for _, c in days for r in rows(c,h)]
    if not records:
        raise ValueError('No training rows')
    edges = np.quantile([f for _,f,_ in records], [1/3,2/3], axis=0).T
    pool, counts, groups = stats(), defaultdict(stats), defaultdict(stats)
    for key, feature, v in records:
        for a in (pool, counts[key], groups[group(feature, edges)]):
            add(a,v)
    return edges, pool, dict(counts), dict(groups)


def run(days):
    if len(days) != 96 or [d for d,_ in days] != sorted(set(d for d,_ in days)):
        raise ValueError('Expected 96 ordered distinct sessions')
    train, test = days[:64], days[64:]
    results = []
    for h in HORIZONS:
        edges, pool, counts, groups = fit_horizon(train,h)
        base = estimate(pool)
        ccache = {k:estimate(a) for k,a in counts.items()}
        mcache = {k:estimate(a,pool) for k,a in groups.items()}
        daily = []
        for _, c in test:
            row = np.zeros(7)
            for key, feature, v in rows(c,h):
                y = np.array([v>0,v<0,v==0])
                fs = (base, ccache.get(key,base), mcache.get(group(feature,edges),base))
                for j,f in enumerate(fs):
                    row[j] += np.sum((f['probability']-y)**2)
                    row[j+3] += abs(f['mean_abs_bp']-abs(v))
                row[6] += 1
            daily.append(row)
        a = np.array(daily)
        means = a.sum(axis=0)[:6]/a[:,6].sum()
        paired = np.column_stack((a[:,2]-a[:,0],a[:,2]-a[:,1],a[:,5]-a[:,3],a[:,5]-a[:,4],a[:,6]))
        results.append(dict(horizon=h, matched=int(a[:,6].sum()), edges=edges.tolist(),
                            brier=means[:3].tolist(), magnitude_mae=means[3:].tolist(),
                            paired_ci=interval(paired), groups=len(groups)))
    return dict(model_order=['pooled','count','magnitude'], primary_horizon=15, results=results)


if __name__ == '__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]))), indent=2))
