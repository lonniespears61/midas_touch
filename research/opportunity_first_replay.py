"""Opportunity-first, chronological historical learning. No broker or order path.

All discoveries for a day occur AFTER its frozen-prior-state simulated decisions.
A prediction (precursor) can schedule a future confirmation; confirmation must
occur before the next observed modeled entry. Stock bar-close marks and option
interval quote samples are distinct research bases, never actual fills.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, time
from decimal import Decimal, ROUND_CEILING
import gzip
import hashlib
import json
from pathlib import Path
import re

from midas_core.atomic_output import write_json_new
from midas_core.session_calendar import ET, session_hours
from midas_core.trade_opportunity import CostEstimate
from midas_core.trade_pattern_research import movement

VERSION = "opportunity-first.v1"
MINUTE = 60
NANO = 10**9
LENGTHS = (1, 2, 3, 4, 6)
LEADS = (1, 5, 15, 30, 60)
BASES = {"stock_close_proxy", "option_interval_quote"}


@dataclass(frozen=True)
class Point:
    at: int  # UTC completed observation / historical availability proxy
    bid: int
    ask: int
    no_trade: bool = False


def nsprice(value):
    x = Decimal(str(value)) * NANO
    if not x.is_finite() or x <= 0 or x != x.to_integral_value():
        raise ValueError("Expected positive exact nanounit price")
    return int(x)


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat()


def parse_at(value):
    if isinstance(value, int):
        at = value
    else:
        d = datetime.fromisoformat(value.replace("Z","+00:00"))
        if d.utcoffset() is None or d.second or d.microsecond:
            raise ValueError("Expected aware minute observation")
        at = int(d.timestamp())
    if at % MINUTE:
        raise ValueError("Off-grid minute observation")
    return at


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",",":"),
                                    allow_nan=False).encode()).hexdigest()


def points(rows, basis):
    out=[]
    for row in rows:
        t=parse_at(row["at"])
        if basis=="stock_close_proxy":
            if "volume" not in row:
                raise ValueError("Stock trade-volume status required")
            volume=Decimal(str(row["volume"]))
            if not volume.is_finite() or volume<0:
                raise ValueError("Invalid volume")
            p=nsprice(row["close"])
            value=Point(t,p,p,volume==0)
        else:
            value=Point(t,nsprice(row["bid"]),nsprice(row["ask"]))
        if value.ask<value.bid or (out and out[-1].at>=t):
            raise ValueError("Crossed quote or reordered/duplicate observations")
        out.append(value)
    return out


def segments(rows):
    a=0
    for i,row in enumerate(rows):
        if row.no_trade:
            if i>a: yield a,i
            a=i+1
        elif i>a and row.at-rows[i-1].at!=MINUTE:
            yield a,i
            a=i
    if a<len(rows):yield a,len(rows)


def features(rows):
    """Observed prefix suffixes only. No future high/low or implicit gap fill."""
    out=[()] * len(rows)
    for a,b in segments(rows):
        trail=""
        for i in range(a+1,b):
            trail=(trail+movement(rows[i-1],rows[i]))[-max(LENGTHS):]
            now=(rows[i].bid+rows[i].ask)
            old=(rows[i-1].bid+rows[i-1].ask)
            magnitude=abs(now-old)*10000//old
            # Explicit bounded coarse scale; no preferred direction/magnitude.
            band="0" if magnitude==0 else str(magnitude.bit_length())
            out[i]=tuple(f"{length}:{trail[-length:]}" for length in LENGTHS if len(trail)>=length)
            if len(trail)>=2:out[i]+= (f"2:{trail[-2:]}:mag{band}",)
    return out


def opportunity_windows(rows, begin):
    """Linear hindsight map: strongest low-to-later-high plus local rise waves.

    Used only after the session's replay. Never supplies a trade exit directly.
    Each entry requires at least one prior observable minute in its segment.
    """
    found=set()
    for a,b in segments(rows):
        start=next((i for i in range(a+1,b) if rows[i].at>=begin),b)
        if start>=b-1:continue
        low=start
        best=None
        local_low=start
        local_peak=start
        for j in range(start+1,b):
            gain=rows[j].bid-rows[low].ask
            if gain>0 and (best is None or gain>best[0]):
                best=(gain,low,j)
            if rows[j].ask<rows[low].ask:low=j
            if rows[j].bid>=rows[local_peak].bid:
                local_peak=j
            elif local_peak>local_low:
                if rows[local_peak].bid>rows[local_low].ask:
                    found.add((local_low,local_peak))
                local_low=local_peak=j
            if rows[j].ask<rows[local_low].ask:
                local_low=local_peak=j
        if local_peak>local_low and rows[local_peak].bid>rows[local_low].ask:
            found.add((local_low,local_peak))
        if best:found.add(best[1:])
    return sorted(found)


def rule_key(basis,right,lead,precursor,confirm,exit_clue):
    return json.dumps([basis,right,lead,precursor,confirm,exit_clue],separators=(",",":"))


def new_rule():
    return dict(discovered=0,discovery_days=[],symbols=[],hold_hist={},evaluated=0,
                wins=0,losses=0,net_nano=0,missed_confirmation=0,unresolved=0,
                gross_nano=0,last_day=None)


def duration(rule):
    hist=rule["hold_hist"];total=sum(hist.values());k=(total+1)//2
    for t,n in sorted((int(k),v) for k,v in hist.items()):
        k-=n
        if k<=0:return t
    raise ValueError("Unlearned duration")


def ready(rule,basis):
    # Two observations on separate days is the literal first recurrence, not
    # a paper release threshold. Stock recurrence must span separate symbols.
    return (len(rule["discovery_days"])>=2 and
            (basis!="stock_close_proxy" or len(rule["symbols"])>=2) and
            rule["evaluated"]>0 and rule["net_nano"]>0)


def rank(rule):
    return (rule["net_nano"]/max(1,rule["evaluated"]),
            rule["wins"]/max(1,rule["evaluated"]),
            len(rule["discovery_days"]),rule["discovered"])


def prior_index(state,basis,right):
    idx=defaultdict(list)
    for key,r in state.items():
        b,typ,lead,pre,conf,exit_clue=json.loads(key)
        if b==basis and typ==right:
            idx[pre].append((key,r,lead,conf,exit_clue,duration(r)))
    # Best supported entry/confirmation/exit variant per observed precursor;
    # unselected alternatives stay in state as discoveries, not outcomes.
    return {k:max(v,key=lambda x:(ready(x[1],basis),rank(x[1]),x[0])) for k,v in idx.items()}


def simulated(rows, f, index, basis, instrument, begin, day_end, factor, cost_nano):
    """One nonoverlapping modeled position per path. All choices from prior state.

    Process expiry/confirmation/entry/exit in observed-time order. No prediction
    is rewritten after a later sample; gap/failed-confirmation stay explicit.
    """
    out=[];pending=None;active=None;exit_pending=False
    for i,q in enumerate(rows):
        if q.at<begin or q.at>day_end:continue
        prev=rows[i-1] if i else None
        gap=not prev or q.at-prev.at!=MINUTE or q.no_trade or prev.no_trade
        if gap:
            if pending:
                pending.update(status="unresolved_before_entry");out.append(pending)
                pending=None
            if active:
                active.update(status="unresolved_while_open");out.append(active)
                active=None;exit_pending=False
            continue
        if active is not None:
            if exit_pending:
                gross=(q.bid-active["entry_ask_nano"])*factor
                active.update(status="closed",exit_at=stamp(q.at),exit_bid_nano=q.bid,
                    gross_nano=gross,net_nano=gross-cost_nano)
                out.append(active);active=None;exit_pending=False
                continue
            if active["exit_clue"] in f[i] or q.at>=active["exit_signal_deadline"]:
                active["exit_signal_at"]=stamp(q.at);exit_pending=True
            continue
        if pending is not None:
            if q.at==pending["confirmation_at_epoch"]:
                if pending["confirm_clue"] not in f[i]:
                    pending.update(status="confirmation_absent");out.append(pending);pending=None
                else:pending["confirmation_seen_at"]=stamp(q.at)
            elif q.at==pending["entry_at_epoch"]:
                if not pending.get("confirmation_seen_at"):
                    pending.update(status="confirmation_absent");out.append(pending);pending=None
                else:
                    pending.update(entry_at=stamp(q.at),entry_ask_nano=q.ask)
                    active=pending;pending=None
                    if q.at>=active["exit_signal_deadline"]:
                        active["exit_signal_at"]=stamp(q.at);exit_pending=True
            elif q.at>pending["entry_at_epoch"]:
                pending.update(status="unresolved_before_entry");out.append(pending);pending=None
            continue
        matches=[index[k] for k in f[i] if k in index]
        if not matches:continue
        key,r,lead,conf,exit_clue,hold=max(matches,key=lambda x:(ready(x[1],basis),rank(x[1]),x[0]))
        entry=q.at+lead*MINUTE
        # Test only windows for which even an early exit can be observed.
        if entry+MINUTE>day_end:continue
        confirmation=entry-MINUTE
        prediction=dict(instrument=instrument,rule=key,kind="prediction" if ready(r,basis) else "shadow",
            predicted_at=stamp(q.at),confirmation_at=stamp(confirmation),confirmation_at_epoch=confirmation,
            entry_expected_at=stamp(entry),entry_at_epoch=entry,confirm_clue=conf,exit_clue=exit_clue,
            exit_expected_at=stamp(min(entry+hold*MINUTE,day_end)),
            exit_signal_deadline=min(entry+(hold-1)*MINUTE,day_end-MINUTE),
            prior_resolved=r["evaluated"],prior_profit_confidence=r["wins"]/r["evaluated"] if r["evaluated"] else None,
            prior_expected_net_nano=r["net_nano"]/r["evaluated"] if r["evaluated"] else None,
            prior_repeat_days=len(r["discovery_days"]),prior_distinct_symbols=len(r["symbols"]))
        if lead==1:
            if conf not in f[i]:
                prediction.update(status="confirmation_absent");out.append(prediction);continue
            prediction["confirmation_seen_at"]=stamp(q.at)
        pending=prediction
    if pending:
        pending.update(status="unresolved_before_entry");out.append(pending)
    if active:
        active.update(status="unresolved_while_open");out.append(active)
    return out


def register_discoveries(rows,f,windows,state,basis,right,instrument,day,factor,cost_nano):
    records=[];keys=set()
    for i,j in windows:
        gross=(rows[j].bid-rows[i].ask)*factor
        if gross<=cost_nano:continue
        hold=(rows[j].at-rows[i].at)//MINUTE
        record=dict(instrument=instrument,buy_at=stamp(rows[i].at),sell_at=stamp(rows[j].at),
                    gross_nano=gross,net_nano=gross-cost_nano,precursor_examples=[],precursor_count=0)
        for lead in LEADS:
            k=i-lead
            if k<0 or rows[i].at-rows[k].at!=lead*MINUTE:continue
            if any(x.no_trade for x in rows[k:i+1]):continue
            if not f[k] or not f[i-1] or not f[j-1]:continue
            # Pair clues of the same suffix scale where possible; this is
            # opportunity-derived, not an exhaustive prefabricated grid.
            for pre in f[k]:
                scale=pre.split(":")[0]
                confirms=[x for x in f[i-1] if x.split(":")[0]==scale]
                exits=[x for x in f[j-1] if x.split(":")[0]==scale]
                for conf in confirms:
                    for sell in exits:
                        key=rule_key(basis,right,lead,pre,conf,sell)
                        r=state.setdefault(key,new_rule())
                        r["discovered"]+=1
                        if day not in r["discovery_days"]:r["discovery_days"].append(day)
                        if basis=="stock_close_proxy" and instrument not in r["symbols"]:
                            r["symbols"].append(instrument)
                        # Exact option outcomes never cross contracts; right
                        # controls grouping of relative shape evidence.
                        if basis=="option_interval_quote" and instrument not in r["symbols"] and len(r["symbols"])<2:
                            r["symbols"].append(instrument)
                        hist=r["hold_hist"];hist[str(hold)]=hist.get(str(hold),0)+1
                        r["last_day"]=day
                        keys.add(key)
                        record["precursor_count"]+=1
                        if len(record["precursor_examples"])<5:record["precursor_examples"].append(key)
        records.append(record)
    return records,keys


def watch_list(state):
    result=[]
    for key,r in state.items():
        b,right,lead,pre,confirm,exit_clue=json.loads(key)
        if ready(r,b):
            def plain(clue):
                bits=clue.split(":")
                return ", ".join({"U":"up","D":"down","F":"flat","X":"mixed"}[c] for c in bits[1]) + (
                    " (matching observed magnitude band)" if len(bits)>2 else "")
            result.append(dict(rule=key,expected_profit_confidence=r["wins"]/r["evaluated"],
                expected_net_nano=r["net_nano"]/r["evaluated"],
                typical_hold_minutes=duration(r),resolved=r["evaluated"],
                repeat_days=len(r["discovery_days"]),
                plain_watch=f"If {plain(pre)}, look for {plain(confirm)} in {lead} minute(s) "
                    f"before a modeled buy; look for {plain(exit_clue)} to sell.",
                expected_net_usd=round(r["net_nano"]/r["evaluated"]/NANO,6)))
    result.sort(key=lambda x:(-x["expected_net_nano"],-x["resolved"],x["rule"]))
    return result


def learn_day(day, paths, previous, costs, source):
    """Freeze all prior state; evaluate all paths first, THEN update/discover."""
    d=date.fromisoformat(day);bounds=session_hours(d)
    if not bounds:raise ValueError("Invalid exchange date")
    factor=costs.quantity
    cost_nano=int((costs.total*NANO).to_integral_value(rounding=ROUND_CEILING))
    # Clone so another instrument's same-day outcomes cannot affect its forecast.
    state=json.loads(json.dumps(previous,allow_nan=False))
    if not paths:
        return dict(date=day,source=source,status="no_eligible_paths",predictions=[],discovery_windows=[],discovery_window_count=0,
                    learned_state=state,next_watch=watch_list(state),knowledge_changes=[],actual_fills=False,order_authorized=False)
    prepared=[];all_out=[];new=[];seen=set();old_keys=set(previous);observed_precursors=set();pre_cutoff=[]
    indexes={}
    for path in paths:
        basis=path["basis"];instrument=path["instrument"];right=path.get("right","stock")
        if basis not in BASES or not isinstance(instrument,str) or not instrument or instrument in seen:
            raise ValueError("Invalid or duplicate instrument path")
        seen.add(instrument)
        if basis=="option_interval_quote":
            m=re.fullmatch(r"SPY\s*(\d{6})([CP])(\d{8})",instrument)
            if not m or m[1]!=d.strftime("%y%m%d") or right!=m[2]:
                raise ValueError("Exact same-day SPY option identity required")
            multiplier=100;begin=int(bounds[0].timestamp())
        else:
            if right!="stock":raise ValueError("Unexpected stock right")
            multiplier=1;begin=int(datetime.combine(d,time(3),ET).timestamp())
        end=int(bounds[1].timestamp())
        rr=path["points"] if "points" in path else points(path["rows"],basis)
        if any(p.at>end for p in rr) or any(a.at>=b.at for a,b in zip(rr,rr[1:])):
            raise ValueError("Future or reordered session records")
        if basis=="option_interval_quote" and any(p.at<begin for p in rr):
            raise ValueError("Option outside session")
        f=features(rr)
        if basis=="stock_close_proxy":
            before=[q for q in rr if q.at<=begin]
            if before:
                early=opportunity_windows(before,before[0].at)
                top=max(early,key=lambda pair:before[pair[1]].bid-before[pair[0]].ask,default=None)
                pre_cutoff.append(dict(instrument=instrument,observations=len(before),
                    path_first_at=stamp(before[0].at),path_last_at=stamp(before[-1].at),
                    path_first_price_nano=before[0].ask,path_last_price_nano=before[-1].bid,
                    strongest_pre_cutoff_window=None if top is None else
                    dict(buy_at=stamp(before[top[0]].at),sell_at=stamp(before[top[1]].at),
                         gross_nano=(before[top[1]].bid-before[top[0]].ask)*factor),
                    scope="retrospective selected cohort, not predictive pre-cutoff universe"))
        observed_precursors.update((basis,right,k) for i,fs in enumerate(f) if begin<=rr[i].at<=end for k in fs)
        scope=(basis,right)
        if scope not in indexes:indexes[scope]=prior_index(previous,basis,right)
        all_out.extend(simulated(rr,f,indexes[scope],basis,instrument,begin,end,factor*multiplier,cost_nano))
        prepared.append((basis,right,instrument,rr,f,begin,factor*multiplier))
    for x in all_out:
        r=state[x["rule"]]
        if x["status"]=="closed":
            r["evaluated"]+=1;r["wins"]+=x["net_nano"]>0;r["losses"]+=x["net_nano"]<0
            r["net_nano"]+=x["net_nano"];r["gross_nano"]+=x["gross_nano"]
        elif x["status"]=="confirmation_absent":r["missed_confirmation"]+=1
        else:r["unresolved"]+=1
    recognized=set()
    for basis,right,instrument,rr,f,begin,amount in prepared:
        discovered,keys=register_discoveries(rr,f,opportunity_windows(rr,begin),state,
                                             basis,right,instrument,day,amount,cost_nano)
        new.extend(discovered);recognized.update(keys)
    next_watch=watch_list(state)
    prior_precursor_seen=[key for key in sorted(previous) if
        (json.loads(key)[0],json.loads(key)[1],json.loads(key)[3]) in observed_precursors]
    predictions=[x for x in all_out if x["kind"]=="prediction"]
    closed=[x for x in predictions if x["status"]=="closed"]
    def belief(r,b):
        if not r:return None
        n=r["evaluated"]
        return dict(resolved=n,profit_confidence=r["wins"]/n if n else None,
                    expected_net_nano=r["net_nano"]/n if n else None,
                    repeat_days=len(r["discovery_days"]),ready=ready(r,b))
    changes=[]
    for key,r in state.items():
        b=json.loads(key)[0];before=belief(previous.get(key),b);after=belief(r,b)
        if before!=after:changes.append(dict(rule=key,before=before,after=after))
    net=sum(x["net_nano"] for x in closed)
    wins=sum(x["net_nano"]>0 for x in closed);losses=sum(x["net_nano"]<0 for x in closed)
    owner_summary={
        "date_reviewed":day,
        "what_we_learned":f"{len(new)} profitable historical windows; {len(recognized&old_keys)} earlier opportunity clues repeated; {len(recognized-old_keys)} new candidates.",
        "what_changed":f"{len(changes)} new or revised beliefs; {len(next_watch)} watch rules available for the next session.",
        "did_the_mechanics_work":f"{sum('confirmation_seen_at' in x for x in predictions)} predicted confirmations observed; {len(closed)} hypothetical transactions completed.",
        "were_we_right":f"{wins} modeled winning trades, {losses} modeled losing trades; {len(predictions)-len(closed)} uncompleted or non-confirmed predictions.",
        "modeled_profit_or_loss_usd":str(Decimal(net)/NANO) if closed else None,
        "actual_paper_profit_or_loss_usd":None,
        "tomorrow_top_watch":next_watch[:3],
        "action":"Continue with the next completed session; no actual order authorized."
    }
    return dict(date=day,source=source,status="replayed",owner_summary=owner_summary,pre_cutoff=pre_cutoff,knowledge_changes=changes,prior_rule_count=len(previous),
        recognized_rules=sorted(recognized&old_keys),new_rules=sorted(recognized-old_keys),
        prior_precursors_seen=prior_precursor_seen,
        prior_precursors_not_seen=sorted(old_keys-set(prior_precursor_seen)),
        discovery_window_count=len(new),discovery_windows=sorted(new,key=lambda x:(-x["net_nano"],x["buy_at"],x["instrument"]))[:50],predictions=predictions,shadow_outcomes=[x for x in all_out if x["kind"]=="shadow"],
        earliest_prediction_at=min((x["predicted_at"] for x in predictions),default=None),
        modeled_prediction_net_nano=net if closed else None,
        modeled_net_scope="sum of per-instrument nonoverlapping modeled closed episodes; not bank/portfolio P&L",
        prediction_wins=sum(x["net_nano"]>0 for x in closed),prediction_losses=sum(x["net_nano"]<0 for x in closed),
        next_watch=next_watch,learned_state=state,actual_fills=False,order_authorized=False)


def run_days(dates, loader, output, costs, *, config):
    """Atomic immutable per-day output is both the learning record and checkpoint."""
    if not dates or len(set(dates))!=len(dates):
        raise ValueError("Explicit unique session dates required")
    output.mkdir(parents=True,exist_ok=True)
    config_hash=digest([VERSION,costs.record(),config])
    completed=sorted(output.glob("????-??-??.json"))
    state={};last=None
    if completed:
        saved=json.loads(completed[-1].read_text(encoding="utf-8"))
        if saved["config_hash"]!=config_hash:
            raise ValueError("Checkpoint config changed; use separate output")
        state=saved["learned_state"];last=saved["date"]
    for day in sorted(set(dates)):
        if last and day<=last:continue
        if last:
            expected=date.fromisoformat(last)+timedelta(days=1)
            while session_hours(expected) is None:expected+=timedelta(days=1)
            if day!=expected.isoformat():raise ValueError("Missing intervening exchange date; do not skip learning")
        paths,source=loader(day)
        record=learn_day(day,paths,state,costs,source)
        record.update(version=VERSION,config_hash=config_hash,costs=costs.record())
        write_json_new(output/(day+".json"),record)
        state=record["learned_state"];last=day
        print(json.dumps({"date":day,"status":record["status"],"checkpoint_saved":True},sort_keys=True),flush=True)
    return last


def normalized_loader(root, kind):
    index={}
    for path in root.glob("*.json*"):
        m=re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.json(.gz)?",path.name)
        if not m:continue
        if m[1] in index:raise ValueError("Duplicate normalized date file")
        index[m[1]]=path
    def load(day):
        path=index[day]
        raw=path.read_bytes()
        obj=json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)
        if obj["date"]!=day or obj.get("kind")!=kind or obj.get("provenance") not in ("historical_development","synthetic"):
            raise ValueError("Local authorized chronological input required")
        if kind=="stock" and obj.get("provenance")!="synthetic" and obj.get("verified_dated_cohort") is not True:
            raise ValueError("Verified dated stock cohort required")
        if any(p["basis"]!=("stock_close_proxy" if kind=="stock" else "option_interval_quote") for p in obj["paths"]):
            raise ValueError("Mixed stock/option inputs")
        return obj["paths"],{"sha256":hashlib.sha256(raw).hexdigest(),"provenance":obj["provenance"]}
    return sorted(index),load


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind",choices=("stock","option"),required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--input-dir",type=Path)
    group.add_argument("--stock-db",type=Path)
    group.add_argument("--option-root",type=Path)
    p.add_argument("--cohort",type=Path)
    p.add_argument("--option-decoder",type=Path,help="Existing local PR #103 learn_option_quotes.py if not importable")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--costs",type=Path,required=True)
    args=p.parse_args()
    try:
        costs=CostEstimate(**json.loads(args.costs.read_text(encoding="utf-8-sig")))
        if args.input_dir:
            days,load=normalized_loader(args.input_dir,args.kind)
        else:
            from research.opportunity_first_sources import stock_loader,option_loader
            if args.stock_db and args.kind=="stock" and args.cohort:
                days,load=stock_loader(args.stock_db,args.cohort)
            elif args.option_root and args.kind=="option":
                days,load=option_loader(args.option_root,args.option_decoder)
            else:raise ValueError("Choose matching local source kind and required cohort")
        run_days(days,load,args.output,costs,config={"kind":args.kind,"lead_minutes":LEADS,"lengths":LENGTHS})
        return 0
    except Exception as exc:
        print(json.dumps({"status":"stopped","error_type":type(exc).__name__,"order_authorized":False}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
