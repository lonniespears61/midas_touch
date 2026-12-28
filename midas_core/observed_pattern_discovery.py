"""Deterministic first-pass discovery on the existing historical replay input.

No provider/broker calls, no trading, no selected rule. Only authorized
development sessions (or explicit synthetic fixtures), never reserved data.
Bar completion is the historical availability approximation used by replay.
Returns describe underlying closes, NOT executable option/stock net profit.
"""
import argparse
from collections import defaultdict,deque
from datetime import timedelta
import json
from math import sqrt,isfinite
from pathlib import Path

from midas_core.probability_replay import _stamp,_price,MINUTE
from midas_core.probability_learning import LearningKey
from midas_core.session_calendar import ET
from midas_core.trade_opportunity import _id

VERSION="observed-candle-discovery.v1"


class Tally:
    def __init__(self):
        self.n=self.up=self.down=self.flat=self.missing=0
        self.total=self.absolute=self.positive=self.negative=0.0
        self.sessions=set()
        self.nonoverlap=0
        self.last_end=None

    def add(self,change,ordinal,start,end):
        if change is None:
            self.missing+=1
            return
        self.n+=1
        self.up+=change>0
        self.down+=change<0
        self.flat+=change==0
        self.total+=change
        self.absolute+=abs(change)
        self.positive+=max(change,0)
        self.negative+=min(change,0)
        self.sessions.add(ordinal)
        # Counts disjoint complete observation-to-outcome windows only;
        # disjoint does not imply independent market outcomes.
        if self.last_end is None or start>self.last_end:
            self.nonoverlap+=1
            self.last_end=end

    def report(self):
        n=self.n
        return dict(observed=self.n+self.missing,matured=n,missing=self.missing,
                    distinct_sessions=len(self.sessions),nonoverlap=self.nonoverlap,
                    up=self.up,down=self.down,flat=self.flat,
                    probability_up=self.up/n if n else None,
                    probability_down=self.down/n if n else None,
                    probability_flat=self.flat/n if n else None,
                    mean_return_bp=self.total/n if n else None,
                    mean_absolute_return_bp=self.absolute/n if n else None,
                    mean_up_bp=self.positive/self.up if self.up else None,
                    mean_down_bp=self.negative/self.down if self.down else None)


class Correlation:
    """Online centered Pearson moments; correlation is not causal evidence."""
    def __init__(self):
        self.n=0
        self.x=self.y=self.xx=self.yy=self.xy=0.0
        self.sessions=set()

    def add(self,x,y,ordinal):
        self.n+=1
        dx,dy=x-self.x,y-self.y
        self.x+=dx/self.n
        self.y+=dy/self.n
        self.xx+=dx*(x-self.x)
        self.yy+=dy*(y-self.y)
        self.xy+=dx*(y-self.y)
        self.sessions.add(ordinal)

    def report(self):
        denom=sqrt(max(0,self.xx)*max(0,self.yy))
        return dict(pairs=self.n,distinct_sessions=len(self.sessions),
                    correlation=max(-1.0,min(1.0,self.xy/denom)) if denom else None)


def _ints(values,minimum,maximum,limit):
    if (not isinstance(values,(list,tuple)) or not 1<=len(values)<=limit
            or any(type(v) is not int or not minimum<=v<=maximum for v in values)
            or len(set(values))!=len(values)):
        raise ValueError("Explicit distinct bounded search values required")
    return tuple(sorted(values))


def discover(payload,*,lengths,horizons,lags,min_occurrences,min_sessions,top=50,
             stride=1, max_work=100_000_000):
    """Scan every eligible endpoint with observed suffixes, not 3**n strings.

    Stride is the completed close sampling interval in minutes, aligned to
    session opening. Run several strides independently for multi-scale search.
    Lags are *elapsed wall-clock minutes*, not row offsets. Correlate contiguous
    one-minute returns only at exact matching timestamps, separating within-
    and between-session pairs. No gap filling or overnight price imputation.
    The caller must verify source and authorized development boundaries.
    """
    lengths=_ints(lengths,1,16,16)
    horizons=_ints(horizons,1,390,64)
    lags=_ints(lags,1,60*24*90,2048)
    if (type(stride) is not int or not 1<=stride<=390
            or type(min_occurrences) is not int or min_occurrences<1
            or type(min_sessions) is not int or min_sessions<1
            or type(top) is not int or not 1<=top<=10000
            or type(max_work) is not int or not 1<=max_work<=1_000_000_000):
        raise ValueError("Explicit bounded discovery policy required")
    if any(h%stride for h in horizons):
        raise ValueError("Target horizons must align with sampling interval")
    provenance=payload["provenance"]
    if provenance not in ("historical_development","synthetic"):
        raise ValueError("Development or synthetic input only")
    market=payload["market"]
    LearningKey(*(market[k] for k in ("instrument","feed","price_basis","session_kind")),
                VERSION,1,1)
    source=payload["sessions"]
    if not isinstance(source,list) or not source:
        raise ValueError("Explicit nonempty development sessions required")
    count=sum(len(s["closes"]) for s in source)
    if count*(len(lengths)*len(horizons)*2+len(lags)+len(horizons)*5)>max_work:
        raise ValueError("Discovery work bound exceeded; split by declared search dimensions")
    tables=defaultdict(Tally)
    baselines=defaultdict(Tally)
    correlations=defaultdict(Correlation)
    returns={}
    previous_ordinal,previous_end=-1,None
    gap_count=0
    max_delta=max(lengths)*stride*MINUTE
    # Distinct session and gap coverage is validated before suffix enumeration.
    for session in source:
        ordinal=session["ordinal"]
        opening,closing=_stamp(session["start"]),_stamp(session["end"])
        if (type(ordinal) is not int or ordinal<=previous_ordinal or opening>=closing
                or (previous_end is not None and opening<previous_end)
                or any(t.second or t.microsecond for t in (opening,closing))):
            raise ValueError("Nonchronological or overlapping sessions")
        previous_ordinal,previous_end=ordinal,closing
        bars=[]
        last=opening
        for row in session["closes"]:
            at,available=_stamp(row["end"]),_stamp(row["available"])
            if not last<at<=closing or at.second or at.microsecond or available!=at:
                raise ValueError("Expected ordered completed historical minute bars")
            price=float(_price(row["price"]))
            if not isfinite(price) or price<=0:
                raise ValueError("Invalid finite close")
            if at-last!=MINUTE:
                gap_count+=1
            bars.append((at,price))
            last=at
        # A new segment begins at each missing minute. Signals and targets
        # may not straddle a gap even if endpoints exist on either side.
        segments=[]
        for at,price in bars:
            if not segments or (at-segments[-1][-1][0])!=MINUTE:
                segments.append([])
            segments[-1].append((at,price))
        for segment in segments:
            for (a,x),(b,y) in zip(segment,segment[1:]):
                change=(y/x-1)*10000
                if not isfinite(change):
                    raise ValueError("Nonfinite return")
                for lag in lags:
                    prior=returns.get(b-timedelta(minutes=lag))
                    if prior is not None:
                        kind="same_session" if ordinal==prior[1] else "cross_session"
                        correlations[(lag,kind)].add(prior[0],change,ordinal)
                returns[b]=(change,ordinal)
            sampled=[(at,price) for at,price in segment
                     if (at-opening)//MINUTE%stride==0]
            recent=deque(maxlen=max(lengths))
            for i,(at,price) in enumerate(sampled):
                if i:
                    prior=sampled[i-1][1]
                    recent.append("U" if price>prior else "D" if price<prior else "F")
                if not recent:
                    continue
                sequence="".join(recent)
                local=at.astimezone(ET)
                mag=abs(price/sampled[i-1][1]-1)*10000
                # Fixed descriptive bins, declared before analysis. No
                # optimized thresholds or volume estimates from closes.
                magnitude="lt1" if mag<1 else "1to5" if mag<5 else "5to10" if mag<10 else "ge10"
                calendar=(str(local.weekday()),str(local.hour))
                for h in horizons:
                    j=i+h//stride
                    due=at+h*MINUTE
                    if due>closing:
                        continue
                    change=None
                    if j<len(sampled) and sampled[j][0]==due:
                        change=(sampled[j][1]/price-1)*10000
                        if not isfinite(change):
                            raise ValueError("Nonfinite outcome")
                    baselines[h].add(change,ordinal,at,due)
                    for family,key in (("weekday",calendar[0]),("hour",calendar[1]),
                                       ("weekday_hour",":".join(calendar)),("magnitude_bp",magnitude)):
                        tables[(family,key,h)].add(change,ordinal,at,due)
                    for length in lengths:
                        if len(sequence)<length:
                            continue
                        pattern=sequence[-length:]
                        start=at-length*stride*MINUTE
                        tables[("sequence",pattern,h)].add(change,ordinal,start,due)
                        tables[("sequence_magnitude",pattern+":"+magnitude,h)].add(change,ordinal,start,due)
    # These are exploratory *descriptive* ranks. Overlapping samples and
    # multiple testing invalidate naive significance claims. A fresh frozen
    # chronological evaluation is required before any rule promotion.
    baseline={str(h):t.report() for h,t in sorted(baselines.items())}
    grouped=defaultdict(list)
    eligible=0
    for (family,key,h),t in tables.items():
        row=t.report()
        if row["matured"]<min_occurrences or row["distinct_sessions"]<min_sessions:
            continue
        eligible+=1
        base=baseline[str(h)]
        row.update(family=family,pattern=key,horizon_minutes=h,
                   baseline_mean_return_bp=base["mean_return_bp"],
                   directional_edge_bp=row["mean_return_bp"]-base["mean_return_bp"],
                   baseline_probability_up=base["probability_up"])
        grouped[family].append(row)
    ranked={}
    for family,rows in grouped.items():
        ranked[family]=sorted(rows,key=lambda r:(-abs(r["directional_edge_bp"]),
                            -r["distinct_sessions"],-r["nonoverlap"],r["pattern"],
                            r["horizon_minutes"]))[:top]
    lag_report=[dict(lag_minutes=lag,scope=scope,**t.report())
                for (lag,scope),t in sorted(correlations.items())]
    config=dict(lengths=list(lengths),horizons=list(horizons),lags=list(lags),
                stride_minutes=stride,min_occurrences=min_occurrences,min_sessions=min_sessions,top=top)
    return dict(version=VERSION,research_id=_id([VERSION,payload,config]),
                market=market,provenance=provenance,availability="bar_completion_approximation",
                configuration=config,sessions=len(source),candles=count,gaps=gap_count,
                observed_candidate_keys=len(tables),eligible_candidate_keys=eligible,
                baseline=baseline,ranked=ranked,elapsed_lag_correlations=lag_report,
                overlapping_samples=True,multiple_comparisons=True,independent_validation=False,
                profit_evaluated=False,actual_fills=False,order_authorized=False,
                method_selected=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path,help="Existing authorized replay JSON, kept local")
    parser.add_argument("--lengths",type=int,nargs="+",required=True)
    parser.add_argument("--horizons",type=int,nargs="+",required=True)
    parser.add_argument("--lags",type=int,nargs="+",required=True)
    parser.add_argument("--min-occurrences",type=int,required=True)
    parser.add_argument("--min-sessions",type=int,required=True)
    parser.add_argument("--stride",type=int,default=1)
    parser.add_argument("--top",type=int,default=50)
    args=parser.parse_args()
    payload=json.loads(args.input.read_text(encoding="utf-8"))
    result=discover(payload,lengths=args.lengths,horizons=args.horizons,lags=args.lags,
                    min_occurrences=args.min_occurrences,min_sessions=args.min_sessions,
                    stride=args.stride,top=args.top)
    print(json.dumps(result,allow_nan=False))


if __name__=="__main__":
    main()
