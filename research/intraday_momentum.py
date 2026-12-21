"""Gao et al. opening-to-closing SPY momentum, fixed retrospective split."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from research.early_spy_evaluation import sessions
from research.sequence_probability import stats, add, estimate, interval


def daily_rows(days):
    previous = None
    for day, closes in days:
        c = np.asarray(closes, dtype=float)
        if c.ndim != 1 or len(c) not in (210, 390) or not np.all(np.isfinite(c) & (c > 0)):
            raise ValueError('Invalid regular session')
        if previous is not None and len(c) == 390:
            yield day, 10000*(c[29]/previous-1), 10000*(c[-1]/c[359]-1)
        previous = c[-1]


def fit(rows):
    a = np.array([(x,y) for _,x,y in rows],dtype=float)
    if len(a) < 2 or np.ptp(a[:,0]) == 0:
        raise ValueError('Insufficient variation')
    intercept,slope = np.linalg.lstsq(np.column_stack((np.ones(len(a)),a[:,0])),a[:,1],rcond=None)[0]
    pool,groups = stats(),defaultdict(stats)
    for x,y in a:
        add(pool,y)
        add(groups[int(np.sign(x))],y)
    return float(intercept),float(slope),float(a[:,1].mean()),estimate(pool),{k:estimate(v,pool) for k,v in groups.items()}


def run(days):
    if len(days)!=96 or [d for d,_ in days]!=sorted(set(d for d,_ in days)):
        raise ValueError('Expected 96 ordered sessions')
    boundary=days[64][0]
    all_rows=list(daily_rows(days))
    train=[r for r in all_rows if r[0]<boundary]
    test=[r for r in all_rows if r[0]>=boundary]
    intercept,slope,mean,base,groups=fit(train)
    a=np.array([(x,y) for _,x,y in test])
    x,y=a.T
    pred=intercept+slope*x
    mse=np.mean((pred-y)**2)
    bmse=np.mean((mean-y)**2)
    daily=[]
    for xi,yi in a:
        f=groups.get(int(np.sign(xi)),base)
        actual=np.array([yi>0,yi<0,yi==0])
        brier=np.sum((f['probability']-actual)**2)
        bbrier=np.sum((base['probability']-actual)**2)
        mae=abs(f['mean_abs_bp']-abs(yi))
        bmae=abs(base['mean_abs_bp']-abs(yi))
        daily.append((brier,bbrier,mae,bmae,brier-bbrier,mae-bmae,1))
    scores=np.array(daily)
    def encode(f):
        return {k:([None if not np.isfinite(q) else float(q) for q in v] if isinstance(v,np.ndarray) else v) for k,v in f.items()}
    return dict(train_n=len(train),test_n=len(test),train_dates=[train[0][0],train[-1][0]],test_dates=[test[0][0],test[-1][0]],intercept_bp=intercept,slope=slope,return_mse_bp2=float(mse),baseline_mse_bp2=float(bmse),relative_r2=float(1-mse/bmse),ols_hits=int(np.sum(np.sign(pred)==np.sign(y))),mean_hits=int(np.sum(np.sign(mean)==np.sign(y))),opening_sign_hits=int(np.sum(np.sign(x)==np.sign(y))),probability_pooled=encode(base),probability_by_opening_sign={k:encode(v) for k,v in groups.items()},scores=scores.mean(axis=0)[:6].tolist(),paired_ci=interval(scores[:,4:]),test_outcomes=[int(np.sum(y>0)),int(np.sum(y<0)),int(np.sum(y==0))])


if __name__=='__main__':
    print(json.dumps(run(sessions(Path(sys.argv[1]))),indent=2,allow_nan=False))
