"""Mr. Jones: validated, read-only intraday market measurements."""
import argparse,json,math,statistics
from datetime import datetime,timedelta
from pathlib import Path
try:
    from boaz_candidates import measure as measure_boaz_candidates
except ImportError:
    def measure_boaz_candidates(*_): return {"candidate_only":True,"available":False}

TIMEFRAMES=(1,3,5)
def parse_time(value):
    parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    if parsed.tzinfo is None: raise ValueError("candle timestamps must include a timezone")
    return parsed

def validate_candles(candles):
    last=None
    for candle in candles:
        if not {"timestamp","open","high","low","close","volume"}.issubset(candle): raise ValueError("Candle is missing required OHLCV fields")
        now=parse_time(candle["timestamp"])
        values=[float(candle[x]) for x in ("open","high","low","close","volume")]
        if not all(math.isfinite(x) for x in values): raise ValueError("OHLCV values must be finite")
        o,h,l,c,v=values
        if min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c) or l>h: raise ValueError("Invalid OHLCV candle")
        if last is not None:
            if now<=last: raise ValueError("Candles must be strictly chronological")
            if now.date()==last.date() and now-last!=timedelta(minutes=1): raise ValueError("Candles must be contiguous one-minute bars within a session")
        last=now

def resample(candles,minutes):
    if minutes==1:return [dict(x) for x in candles]
    groups={}
    for candle in candles:
        dt=parse_time(candle["timestamp"]); key=(dt.date(),(dt.hour*60+dt.minute)//minutes)
        groups.setdefault(key,[]).append(candle)
    result=[]
    for rows in groups.values():
        if len(rows)!=minutes: continue
        stamps=[parse_time(x["timestamp"]) for x in rows]
        if any(b-a!=timedelta(minutes=1) for a,b in zip(stamps,stamps[1:])): continue
        result.append({"timestamp":rows[0]["timestamp"],"open":rows[0]["open"],
            "high":max(x["high"] for x in rows),"low":min(x["low"] for x in rows),
            "close":rows[-1]["close"],"volume":sum(x["volume"] for x in rows)})
    return result

def trend(closes):
    if len(closes)<2:return "insufficient"
    window=closes[-5:]; xbar=(len(window)-1)/2; ybar=sum(window)/len(window)
    denominator=sum((i-xbar)**2 for i in range(len(window)))
    slope=sum((i-xbar)*(v-ybar) for i,v in enumerate(window))/denominator if denominator else 0
    threshold=abs(ybar)*.0002
    return "up" if slope>threshold else "down" if slope<-threshold else "flat"

def analyze_timeframe(candles,minutes):
    bars=resample(candles,minutes)
    if not bars:return {"timeframe_minutes":minutes,"bars":0,"status":"insufficient_complete_bars","trend":"insufficient","last_timestamp":candles[-1]["timestamp"]}
    latest_day=parse_time(bars[-1]["timestamp"]).date()
    session=[x for x in bars if parse_time(x["timestamp"]).date()==latest_day]
    closes=[float(x["close"]) for x in session]; volumes=[float(x["volume"]) for x in session]
    typical=[(float(x["high"])+float(x["low"])+float(x["close"]))/3 for x in session]
    total=sum(volumes); vwap=sum(p*v for p,v in zip(typical,volumes))/total if total else None
    window=closes[-20:]; middle=sum(window)/len(window); deviation=statistics.pstdev(window) if len(window)>=2 else 0
    upper,lower=middle+2*deviation,middle-2*deviation; last=closes[-1]
    prior=session[-21:-1]; support=min((float(x["low"]) for x in prior),default=None); resistance=max((float(x["high"]) for x in prior),default=None)
    comparison=volumes[-21:-1]; avg=sum(comparison)/len(comparison) if comparison else None
    behavior="breakout-above" if resistance is not None and last>resistance else "breakdown-below" if support is not None and last<support else "inside-range"
    return {"timeframe_minutes":minutes,"bars":len(session),"status":"complete","last_timestamp":session[-1]["timestamp"],
        "last_close":last,"trend":trend(closes),"vwap":round(vwap,6) if vwap is not None else None,
        "vwap_scope":"latest trading session only","position_vs_vwap":"above" if vwap is not None and last>vwap else "below" if vwap is not None and last<vwap else "at-or-unknown",
        "relative_volume":round(volumes[-1]/avg,4) if avg else None,"boaz_candidates":measure_boaz_candidates(session,vwap),
        "support":support,"resistance":resistance,"level_behavior":behavior,
        "bollinger":{"periods":len(window),"standard_deviations":2,"deviation_method":"population",
        "middle":round(middle,6),"upper":round(upper,6),"lower":round(lower,6),
        "bandwidth":round((upper-lower)/middle,6) if middle else None,
        "position":"above-upper" if last>upper else "below-lower" if last<lower else "upper-half" if last>=middle else "lower-half",
        "note":"Observation only; not a buy or sell signal."}}

def analyze(payload):
    candles=payload["candles"]
    if not candles:raise ValueError("At least one candle is required")
    validate_candles(candles); views=[analyze_timeframe(candles,x) for x in TIMEFRAMES]
    trends={x["trend"] for x in views if x["trend"]!="insufficient"}
    return {"agent":"Mr. Jones","mode":"read-only observation","symbol":payload["symbol"].upper(),
        "market_status":payload.get("market_status","unknown"),"source":payload.get("source","supplied candles"),
        "source_delay_seconds":payload.get("source_delay_seconds"),"implied_volatility":payload.get("implied_volatility"),
        "timeframe_agreement":next(iter(trends)) if len(trends)==1 else "mixed" if trends else "insufficient",
        "timeframes":views,"warnings":payload.get("warnings",[]),
        "boundaries":["No prediction from price movement alone.","No buy, sell, hold or order instruction.","No direct Cronkite or Carnac communication."]}

def render(report):
    lines=[f"# Mr. Jones — {report['symbol']}","",f"- Mode: {report['mode']}",
           f"- Market status: {report['market_status']}",f"- Source: {report['source']} | delay: {report['source_delay_seconds']}",
           f"- One/three/five-minute trend agreement: {report['timeframe_agreement']}",""]
    for view in report["timeframes"]:
        lines += [f"## {view['timeframe_minutes']}-minute candles","",f"- Status: {view['status']} | bars: {view['bars']}"]
        if view["status"]=="complete":
            b=view["bollinger"]; lines += [f"- Close: {view['last_close']} | trend: {view['trend']}",
                f"- VWAP: {view['vwap']} ({view['vwap_scope']}) | price: {view['position_vs_vwap']}",
                f"- Relative volume: {view['relative_volume']}",
                f"- Support: {view['support']} | resistance: {view['resistance']} | behavior: {view['level_behavior']}",
                f"- Bollinger: lower {b['lower']} | middle {b['middle']} | upper {b['upper']} | method: {b['deviation_method']}"]
        lines.append("")
    lines += ["## Boundaries",""]+[f"- {x}" for x in report["boundaries"]]
    return "\n".join(lines)

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--input",type=Path,required=True); parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parent/"runtime")
    args=parser.parse_args(); report=analyze(json.loads(args.input.read_text(encoding="utf-8"))); args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"jones_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); (args.output/"review.md").write_text(render(report),encoding="utf-8")
    print(f"Mr. Jones report: {args.output/'review.md'}")
if __name__=="__main__":main()
