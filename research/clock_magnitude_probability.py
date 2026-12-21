"""Fixed time-of-day and magnitude comparison, research only."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
from research.early_spy_evaluation import sessions
from research.probability_baseline import HORIZONS, LOOKBACK
from research.magnitude_probability import rows, group, fit_horizon as fit_magnitude
from research.sequence_probability import stats, add, estimate, interval


def clock_rows(closes, h):
    # First regular-session close is 09:31 ET; index 8 closes at 09:39.
    for i, (_, feature, value) in enumerate(rows(closes, h), LOOKBACK):
        yield (i + 1) // 30, feature, value


def fit_horizon(days, h):
    edges, pool, _, magnitudes = fit_magnitude(days, h)
    clocks, joints = defaultdict(stats), defaultdict(stats)
    for _, c in days:
        for clock, feature, v in clock_rows(c,h):
            add(clocks[clock],v)
            add(joints[(clock,group(feature,edges))],v)
    assert sum(a[0].sum() for a in clocks.values()) == pool[0].sum()
    assert sum(a[0].sum() for a in joints.values()) == pool[0].sum()
    return edges, pool, magnitudes, dict(clocks), dict(joints)


def run(days):
    if len(days) != 96 or [d for d,_ in days] != sorted(set(d for d,_ in days)):
        raise ValueError('Expected 96 ordered distinct sessions')
    train, test = days[:64], days[64:]
    results = []
    for h in HORIZONS:
        edges,pool,magnitudes,clocks,joints = fit_horizon(train,h)
        base = estimate(pool)
        mc,tc,jc = [{k:estimate(a,pool) for k,a in g.items()} for g in (magnitudes,clocks,joints)]
        daily=[]
        for _,c in test:
            a=np.zeros(9)
            for clock,feature,v in clock_rows(c,h):
                m=group(feature,edges)
                y=np.array([v>0,v<0,v==0])
                for j,f in enumerate((base,mc.get(m,base),tc.get(clock,base),jc.get((clock,m),base))):
                    a[j]+=np.sum((f['probability']-y)**2)
                    a[j+4]+=abs(f['mean_abs_bp']-abs(v))
                a[8]+=1
            daily.append(a)
        a=np.array(daily)
        means=a.sum(axis=0)[:8]/a[:,8].sum()
        diffs=np.column_stack([a[:,3]-a[:,i] for i in range(3)]+[a[:,7]-a[:,i] for i in range(4,7)]+[a[:,8]])
        results.append(dict(horizon=h,matched=int(a[:,8].sum()),brier=means[:4].tolist(),magnitude_mae=means[4:].tolist(),joint_paired_ci=interval(diffs),clock_groups=len(clocks),joint_groups=len(joints)))
    return dict(model_order=['pooled','magnitude','clock','joint'], primary_horizon=15, results=results)

if __name__=='__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]))),indent=2))
