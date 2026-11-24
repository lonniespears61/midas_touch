"""WP2B aggregate tables. Run with the path to the WP2A SPY_all.csv."""
import csv
import hashlib
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents/02-mr-jones"))
from boaz_candidates import EMA_LENGTHS, ema, macd

DIGEST = "2fa95ca16a08e68491800235a95a075717cdb98da78a23f63695510820f03f25"
HORIZONS = (1, 3, 5, 15, 30, 60)


def forward(close, horizon):
    """One verified contiguous session, endpoint-aligned close-to-close bps."""
    return 10000 * (close[horizon:] / close[:-horizon] - 1)


def signals(bars):
    o, h, l, c, v = bars.T
    win = np.lib.stride_tricks.sliding_window_view
    pad = lambda values, n: np.r_[np.zeros(n), values]
    w = win(c, 5)
    slope = (w @ np.arange(-2, 3)) / 10
    mean = win(c, 20).mean(axis=1)
    std = win(c, 20).std(axis=1)
    width = std / mean
    stack = np.array([ema(c, n) for n in EMA_LENGTHS], dtype=float)
    dif = np.diff(stack, axis=0)
    hist = np.array(macd(c)[2], dtype=float)
    vwap = np.cumsum((h+l+c)/3*v) / np.cumsum(v)
    return {
        "Jones slope": pad(np.sign(slope)*(abs(slope)>w.mean(axis=1)*.0002), 4),
        "VWAP side": np.sign(c-vwap),
        "20-bar breakout": pad((c[20:]>win(h,20).max(1)[:-1]).astype(int)
                               -(c[20:]<win(l,20).min(1)[:-1]),20),
        "Outside Bollinger": pad(np.sign(c[19:]-mean)*(abs(c[19:]-mean)>2*std),19),
        "BOAZ EMA stack": np.all(dif<0,axis=0).astype(int)-np.all(dif>0,axis=0),
        "MACD histogram": np.sign(hist),
        "MACD change": np.r_[np.nan,np.sign(np.diff(hist))],
        "BOAZ widening bands": pad(np.sign(mean[5:]-mean[:-5])*(width[5:]>width[:-5])*(width[:-5]>0),24),
    }


def summarize(days):
    """Ratio of pooled sums, with whole-session percentile bootstrap."""
    a = np.asarray(days, dtype=float)
    if a[:,1].sum()==0:
        return "NA"
    sample = np.random.default_rng(20261124).integers(0,len(a),(3000,len(a)))
    totals = a[sample].sum(axis=1)
    valid = totals[:,1]>0
    lo,hi=np.percentile(totals[valid,0]/totals[valid,1],[2.5,97.5])
    return f"{a[:,0].sum()/a[:,1].sum():.2f} [{lo:.2f}, {hi:.2f}]"


def analyze(days):
    stats=defaultdict(list)
    def add(key, values, scale=1):
        values=np.asarray(values)
        stats[key].append((scale*values.sum(),values.size))
    for date, rows in days:
        reg=[r for r in rows if r['session']=='regular']
        pre=[r for r in rows if r['session']=='pre']
        ends=[datetime.fromisoformat(r['bar_end_utc']) for r in reg]
        if len(reg)!=390 or any(b-a!=timedelta(minutes=1) for a,b in zip(ends,ends[1:])):
            raise ValueError(f"Incomplete regular session {date}")
        bars=np.array([[float(r[k]) for k in ('open','high','low','close','volume')] for r in reg])
        o,_,_,c,_=bars.T
        for h in HORIZONS:
            ret=forward(c,h)
            add(('forward',h,'signed'),ret)
            add(('forward',h,'absolute'),abs(ret))
            add(('forward',h,'positive'),ret>0,100)
        block=np.sign(c[4::5]-o[::5])
        pairs=block[1:]*block[:-1]
        for label, event in [('continue',1),('reverse',-1),('flat',0)]:
            add(('behavior',label),pairs[block[:-1]!=0]==event,100)
        runs=[5*len(list(g)) for sign,g in groupby(block) if sign]
        add(('behavior','run minutes'),runs)
        daily=10000*(c[-1]/o[0]-1)
        add(('behavior','large up'),[daily>=100],100)
        add(('behavior','large down'),[daily<=-100],100)
        add(('behavior','absolute day bp'),[abs(daily)])
        # Magnitude-only observations, same-session absolute moves in basis points.
        win = np.lib.stride_tricks.sliding_window_view
        vol = bars[:,4]
        mean20 = win(c,20).mean(axis=1)
        width = 4*win(c,20).std(axis=1,ddof=1)/mean20
        magnitude = abs(forward(c,15))
        for name, event, offset in [
            ('Volume above prior 20 mean',vol[20:]>win(vol,20).mean(axis=1)[:-1],20),
            ('BOAZ width rising',width[5:]>width[:-5],24),
        ]:
            values=magnitude[offset:]
            flag=event[:len(values)]
            add(('magnitude',name,'on'),values[flag])
            add(('magnitude',name,'off'),values[~flag])
        last=pre[-1]
        lag=(ends[0]-timedelta(minutes=1)-datetime.fromisoformat(last['bar_end_utc'])).total_seconds()/60
        add(('behavior','premarket lag min'),[lag])
        gap=10000*(o[0]/float(last['close'])-1)
        add(('behavior','pre to open abs bp'),[abs(gap)] if lag<=5 else [])
        add(('behavior','pre to open signed bp'),[gap] if lag<=5 else [])
        add(('behavior','gap extends at 09:45'),[gap*(c[14]-o[0])>0] if lag<=5 and gap!=0 else [],100)
        prior=np.r_[np.zeros(5),np.sign(c[5:]-c[:-5])]
        outcome=np.sign(forward(c,15))
        for name, sig in signals(bars).items():
            s=sig[:-15]
            p=prior[:-15]
            mask=np.isfinite(s)&(s!=0)&(p!=0)&(outcome!=0)
            hit=(s[mask]==outcome[mask]).astype(int)
            up=(outcome[mask]>0).astype(int)
            mom=(p[mask]==outcome[mask]).astype(int)
            for col,values in [('hit',hit),('up',up),('momentum',mom),('edge',hit-mom)]:
                add(('indicator',name,col),values,100)
    return stats


def main(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Expected the verified WP2A export")
    with path.open(newline='') as f:
        days=[(d,list(g)) for d,g in groupby(csv.DictReader(f),lambda r:r['bar_start_et'][:10])]
    assert len(days)==90
    for label,part in [('Development',days[:63]),('Evaluation',days[63:])]:
        print(f"\n### {label}, {part[0][0]} through {part[-1][0]}\n")
        stats=analyze(part)
        def cell(*key): return summarize(stats[key])
        def count(*key): return sum(n for _,n in stats[key])
        print('| Horizon (min) | N | Signed bp | Absolute bp | Up % |\n|---:|---:|---:|---:|---:|')
        for h in HORIZONS:
            print('|',h,'|',count('forward',h,'signed'),'|',' | '.join(cell('forward',h,k) for k in ('signed','absolute','positive')),'|')
        print('\n| Behavior | N | Estimate [95% interval] |\n|---|---:|---:|')
        for key in stats:
            if key[0]=='behavior': print('|',key[1],'|',count(*key),'|',cell(*key),'|')
        print('\n| Magnitude feature | On N | On mean absolute bp | Off N | Off mean absolute bp |\n|---|---:|---:|---:|---:|')
        for key in stats:
            if key[0]=='magnitude' and key[2]=='on':
                off=(*key[:2],'off')
                print('|',key[1],'|',count(*key),'|',cell(*key),'|',count(*off),'|',cell(*off),'|')
        print('\n| Single indicator | Matched N | Hit % | Always up % | Trailing direction % | Difference vs trailing (pp) |\n|---|---:|---:|---:|---:|---:|')
        for key in stats:
            if key[0]=='indicator' and key[2]=='hit':
                print('|',key[1],'|',count(*key),'|',' | '.join(cell(*key[:2],k) for k in ('hit','up','momentum','edge')),'|')


if __name__=='__main__':
    main(Path(sys.argv[1]))
