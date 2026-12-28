"""Read-only multi-session stock discovery on verified development evidence.

Completed daily closes identify observed patterns; the first eligible quote
in a predeclared next-session window prices a hypothetical decision. No
broker calls, order authority, overnight permission, or loss-limit changes.
Caller must verify the same listing, USD price basis, no intervening corporate
actions/dividends (or exclude the affected interval), and point-in-time input
coverage. No adjusted-close or assumed execution-price substitution.
"""
import argparse
from collections import Counter
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from itertools import combinations,product
import json
from pathlib import Path
from statistics import median

from midas_core.initial_decisions import _previous_session
from midas_core.prospective_outcome_ledger import Observation,_iso
from midas_core.pythagoras import utc
from midas_core.pattern_profit_learning import Conditions
from midas_core.trade_pattern_research import movement
from midas_core.trade_opportunity import FRESH
from midas_core.session_calendar import ET,session_hours
from midas_core.trade_opportunity import (
    EquityInstrument,VerifiedQuote,CostEstimate,_decimal,_id,
)

VERSION="multiday-stock-discovery.v1"


def _stats(values):
    n=len(values)
    wins=sum(v>0 for v in values)
    losses=sum(v<0 for v in values)
    total=sum(values,Decimal(0))
    balance=peak=drawdown=Decimal(0)
    for v in values:
        balance+=v
        peak=max(peak,balance)
        drawdown=max(drawdown,peak-balance)
    return dict(completed=n,positive=wins,negative=losses,flat=n-wins-losses,
                observed_net=str(total),observed_average_net=str(total/n) if n else None,
                observed_profitable_fraction=str(Decimal(wins)/n) if n else None,
                observed_worst_net=str(min(values)) if n else None,
                observed_best_net=str(max(values)) if n else None,
                closed_trade_drawdown=str(drawdown))


def _sessions(closes,instrument,as_of):
    if (not isinstance(closes,(list,tuple)) or not 2<=len(closes)<=5000
            or any(not isinstance(o,Observation) for o in closes)):
        raise ValueError("Bounded consecutive completed daily close evidence required")
    days=[]
    last=None
    for o in closes:
        day=utc(o.event_at).astimezone(ET).date()
        bounds=session_hours(day)
        if (not bounds or o.instrument!=instrument.instrument or o.session_kind!="regular"
                or utc(o.event_at)!=utc(bounds[1])
                or not utc(o.event_at)<=utc(o.available_at)<=as_of
                or (o.feed,o.price_basis)!=(closes[0].feed,closes[0].price_basis)
                or (last is not None and (day<=last or _previous_session(day)!=last))
                or _decimal(o.price)<=0):
            raise ValueError("Incomplete, mixed, future, or nonconsecutive daily close evidence")
        days.append(day)
        last=day
    if len({o.observation_id for o in closes})!=len(closes):
        raise ValueError("Duplicate daily close evidence")
    return days


def _signals(closes,i,lengths,as_of):
    # i is today's decision session; only completed previous closes can enter
    # the signal. A delayed close is unknown, not a flat or skipped movement.
    result={}
    for n in lengths:
        if i<n+1:
            continue
        prior=closes[i-n-1:i]
        if any(utc(o.available_at)>as_of for o in prior):
            result[n]=None
        else:
            values=[Decimal(str(o.price)) for o in prior]
            result[n]="".join("U" if b>a else "D" if b<a else "F"
                              for a,b in zip(values,values[1:]))
    return result


def _quotes_by_day(quotes,instrument,days,as_of,provenance,offset,window):
    if (not isinstance(quotes,(list,tuple)) or len(quotes)>100000
            or any(not isinstance(q,VerifiedQuote) for q in quotes)):
        raise ValueError("Bounded verified stock quotes required")
    allowed=set(days)
    ordered=sorted(quotes,key=lambda q:q.event_at)
    if len({q.evidence_id for q in ordered})!=len(ordered):
        raise ValueError("Duplicate quote evidence")
    selected={}
    prior=None
    expected="synthetic" if provenance=="synthetic" else "forward_observation"
    for q in ordered:
        day=q.event_at.astimezone(ET).date()
        if (q.contract!=instrument or q.instrument_type!="stock" or q.session_kind!="regular"
                or q.provenance!=expected or q.available_at>as_of or day not in allowed
                or (prior is not None and (q.feed!=prior.feed or
                    q.event_at<=prior.event_at or q.available_at<=prior.available_at))):
            raise ValueError("Mixed or nonchronological stock quote evidence")
        prior=q
        start=q.session_start+offset
        end=min(start+window,q.session_end)
        # Select the first available eligible quote by the declared clock,
        # without looking at later prices or selecting the best quote.
        if start<=q.event_at<=q.available_at<end and day not in selected:
            selected[day]=q
    return selected


def _episode(entry,exit,i,j,costs,carry):
    holding_sessions=j-i
    net=(exit.bid-entry.ask)*costs.quantity-costs.total-carry*holding_sessions
    return dict(entry_id=entry.evidence_id,exit_id=exit.evidence_id,
                entry_at=_iso(entry.available_at),exit_at=_iso(exit.available_at),
                estimated_net=str(net),holding_sessions=holding_sessions,
                elapsed_seconds=(exit.available_at-entry.available_at).total_seconds())


def _replay(entry_pattern,exit_pattern,signals,selected,costs,carry):
    position=None
    episodes=[]
    counts=Counter()
    unresolved=None
    for i,(states,q) in enumerate(zip(signals,selected)):
        pattern=entry_pattern if position is None else exit_pattern
        length=len(pattern)
        if length not in states:
            # Initial warmup. A held position cannot have an earlier warmup.
            if position is not None:
                unresolved="insufficient_exit_history"
                break
            continue
        state=states[length]
        if state is None:
            unresolved="daily_signal_not_available"
            break
        if position is None:
            if state!=pattern:
                continue
            counts["entry_signals"]+=1
            if i<len(exit_pattern)+1:
                counts["insufficient_exit_history"]+=1
                continue
            if q is None:
                unresolved="missing_entry_quote"
                break
            if min(q.ask_size,q.bid_size)<costs.quantity:
                counts["insufficient_entry_size"]+=1
                continue
            position=(i,q)
            counts["entries"]+=1
        else:
            if q is None:
                unresolved="missing_held_position_quote"
                break
            if state!=pattern:
                counts["hold_decisions"]+=1
                continue
            counts["exit_signals"]+=1
            if q.bid_size<costs.quantity:
                unresolved="insufficient_exit_size"
                break
            j,entry=position
            episodes.append(_episode(entry,q,j,i,costs,carry))
            position=None
    if position is not None and unresolved is None:
        unresolved="open_at_research_boundary"
    values=[Decimal(e["estimated_net"]) for e in episodes]
    result=_stats(values)
    result.update(entry_pattern=entry_pattern,exit_pattern=exit_pattern,
                  pattern=entry_pattern+"/"+exit_pattern,
                  entry_signals=counts["entry_signals"],modeled_entries=counts["entries"],
                  insufficient_entry_size=counts["insufficient_entry_size"],
                  insufficient_exit_history=counts["insufficient_exit_history"],
                  exit_signals=counts["exit_signals"],hold_decisions=counts["hold_decisions"],
                  unresolved_reason=unresolved,
                  complete_sample_total_net=result["observed_net"] if not unresolved else None,
                  complete_sample_average_net=result["observed_average_net"] if not unresolved else None,
                  complete_sample_profitable_fraction=result["observed_profitable_fraction"] if not unresolved else None,
                  median_holding_sessions=median(e["holding_sessions"] for e in episodes) if episodes else None,
                  median_elapsed_seconds=median(e["elapsed_seconds"] for e in episodes) if episodes else None,
                  episode_evidence_digest=_id(episodes))
    if position is not None:
        result["unresolved_entry_id"]=position[1].evidence_id
    return result


def _hold_comparison(signals,selected,patterns,costs,carry):
    """Paired incremental liquidation value; independent of purchase price.

    Compare selling at today's bid versus the next session's eligible bid.
    The same sale-cost estimate cancels. Additional one-session holding cost
    is explicit. These overlapping counterfactuals are not portfolio trades.
    """
    values={p:[] for p in patterns}
    missing=Counter()
    for i,(states,q) in enumerate(zip(signals,selected)):
        if i+1>=len(selected):
            break  # next session lies outside the research boundary
        nxt=selected[i+1]
        for p in states.values():
            if p not in values:
                continue
            if (q is None or nxt is None or min(q.bid_size,nxt.bid_size)<costs.quantity):
                missing[p]+=1
                continue
            values[p].append((nxt.bid-q.bid)*costs.quantity-carry)
    output=[]
    for p,net in values.items():
        result=_stats(net)
        # These are hypothetical alternatives, not a sequential portfolio.
        result.pop("closed_trade_drawdown")
        result.update(pattern=p,unresolved_pairs=missing[p],
                      complete_sample_average_incremental_net=(
                          result["observed_average_net"] if not missing[p] else None),
                      complete_sample_probability_holding_better=(
                          result["observed_profitable_fraction"] if not missing[p] else None))
        output.append(result)
    return output


def discover(closes,quotes,*,instrument,scope_id,provenance,as_of,costs,
             carry_per_session,lengths,decision_offset_minutes,quote_window_seconds,
             min_occurrences,min_completed,top=25,max_work=10_000_000):
    """Discover observed daily patterns and rank modeled exact-stock trades.

    The scope is independently verified by the caller. It must cover the
    entire interval, including a consistent unadjusted price basis and listing
    continuity. No raw quote/candle history is returned. The decision window
    and carry model are research parameters, not production policy.
    """
    if (not isinstance(instrument,EquityInstrument) or instrument.category!="US_STOCK"
            or not isinstance(scope_id,str) or not scope_id.strip()
            or provenance not in ("historical_development","synthetic")
            or not isinstance(costs,CostEstimate)
            or not isinstance(lengths,(list,tuple)) or not lengths
            or any(type(n) is not int or not 1<=n<=12 for n in lengths)
            or len(set(lengths))!=len(lengths)
            or any(type(n) is not int or n<1 for n in
                   (quote_window_seconds,min_occurrences,min_completed,top,max_work))
            or type(decision_offset_minutes) is not int or not 0<=decision_offset_minutes<=389
            or quote_window_seconds>300 or top>1000 or max_work>100_000_000):
        raise ValueError("Explicit bounded stock research policy required")
    as_of=utc(as_of)
    carry=_decimal(carry_per_session)
    lengths=sorted(lengths)
    days=_sessions(closes,instrument,as_of)
    offset=timedelta(minutes=decision_offset_minutes)
    window=timedelta(seconds=quote_window_seconds)
    by_day=_quotes_by_day(quotes,instrument,days,as_of,provenance,offset,window)
    signals=[]
    selected=[]
    for i,day in enumerate(days):
        q=by_day.get(day)
        opening,closing=map(utc,session_hours(day))
        # Missing quotes don't imply no opportunity. For such a session
        # only evidence already known at the nominal start can be used.
        at=q.available_at if q else min(opening+offset,closing)
        signals.append(_signals(closes,i,lengths,at))
        selected.append(q)
    counts=Counter(p for states in signals for p in states.values() if p is not None)
    supported=sorted(p for p,n in counts.items() if n>=min_occurrences)
    config=dict(scope_id=scope_id,as_of=_iso(as_of),costs=costs.record(),
                carry_per_session=str(carry),lengths=lengths,
                decision_offset_minutes=decision_offset_minutes,quote_window_seconds=quote_window_seconds,
                min_occurrences=min_occurrences,min_completed=min_completed,top=top,max_work=max_work)
    report=dict(version=VERSION,research_dimension="daily_pattern_comparator",instrument=instrument.instrument,provenance=provenance,
                research_id=_id([VERSION,config,[o.record() for o in closes],
                                 [q.record() for q in selected if q is not None]]),
                configuration=config,sessions=len(days),
                decision_quotes=len(by_day),missing_decision_quotes=len(days)-len(by_day),
                observed_sequences=len(counts),supported_sequences=len(supported),
                candidate_pairs=len(supported)**2,evaluated_pairs=0,
                ranked=[],incomplete_examples=[],incomplete_pairs=0,insufficient_pairs=0,
                hold_vs_sell=_hold_comparison(signals,selected,supported,costs,carry),
                actual_fills=False,order_authorized=False,method_selected=False,
                independent_validation=False,modeled_quote_results=True)
    if not supported:
        return dict(report,status="insufficient_sequence_support")
    if len(days)*len(supported)**2>max_work:
        return dict(report,status="work_bound_exceeded")
    ranked=[]
    for a,b in product(supported,repeat=2):
        r=_replay(a,b,signals,selected,costs,carry)
        report["evaluated_pairs"]+=1
        if r["unresolved_reason"] is not None:
            report["incomplete_pairs"]+=1
            if len(report["incomplete_examples"])<top:
                report["incomplete_examples"].append(r)
        elif r["completed"]<min_completed:
            report["insufficient_pairs"]+=1
        else:
            ranked.append(r)
    ranked.sort(key=lambda r:(-Decimal(r["complete_sample_total_net"]),
                              Decimal(r["closed_trade_drawdown"]),
                              -r["completed"],r["pattern"]))
    return dict(report,status="exploratory_ranked" if ranked else "no_complete_supported_rule",
                rankable_pairs=len(ranked),ranked=ranked[:top])


def run_payload(data):
    """Local verified development export, not a provider parser or verifier."""
    instrument=EquityInstrument(**data["instrument"])
    provenance=data["provenance"]
    def parse(t):
        return utc(datetime.fromisoformat(t))
    closes=[Observation(instrument.instrument,data["daily_feed"],data["daily_price_basis"],
              "regular",row["session"],parse(row["event_at"]),parse(row["available_at"]),
              row["price"],row["observation_id"]) for row in data["closes"]]
    quotes=[VerifiedQuote(instrument,row["feed"],row["evidence_id"],parse(row["event_at"]),
              parse(row["available_at"]),row["bid"],row["ask"],row["bid_size"],row["ask_size"],
              row["delay_minutes"],"synthetic" if provenance=="synthetic" else "forward_observation")
              for row in data["quotes"]]
    as_of=parse(data["as_of"])
    if provenance!="synthetic" and as_of>datetime.now(timezone.utc):
        raise ValueError("Future development evidence boundary")
    return discover(closes,quotes,instrument=instrument,scope_id=data["scope_id"],
              provenance=provenance,as_of=as_of,costs=CostEstimate(**data["costs"]),
              **data["search"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verified_development_export",type=Path)
    args=parser.parse_args()
    data=json.loads(args.verified_development_export.read_text(encoding="utf-8-sig"))
    print(json.dumps(run_payload(data),allow_nan=False))


if __name__=="__main__":
    main()
