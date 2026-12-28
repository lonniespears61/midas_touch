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
from midas_core.pattern_profit_learning import Conditions,_distribution
from midas_core.trade_pattern_research import movement
from midas_core.trade_opportunity import FRESH
from midas_core.session_calendar import ET,session_hours
from midas_core.trade_opportunity import (
    EquityInstrument,VerifiedQuote,CostEstimate,_decimal,_id,
)

VERSION="multiday-stock-discovery.v1"


def _stats(values):
    n=len(values)
    dist=_distribution(values)
    wins=dist["counts"]["profit"]
    losses=dist["counts"]["loss"]
    total=sum(values,Decimal(0))
    balance=peak=drawdown=Decimal(0)
    for v in values:
        balance+=v
        peak=max(peak,balance)
        drawdown=max(drawdown,peak-balance)
    return dict(completed=n,positive=wins,negative=losses,flat=n-wins-losses,
                observed_net=str(total),observed_average_net=dist["expected_net"],
                observed_profitable_fraction=dist["probabilities"]["profit"],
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
            if i<len(exit_pattern):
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



def _event_stats(values):
    result=_stats(values)
    result.pop("closed_trade_drawdown")
    return result


def _context_key(items):
    # Stable structured labels, not concatenation of unescaped names.
    return json.dumps(dict(items),sort_keys=True,separators=(",",":"))


def _event_coverage(previous,q,max_gap):
    if previous is None:
        return True
    if previous.session_start==q.session_start:
        return q.event_at-previous.event_at<=max_gap
    # A weekend or exchange holiday is not a missing trading session.
    # Across-session paths require both observed edges and adjacent
    # exchange sessions. Do not bridge an unobserved regular session.
    day=q.event_at.astimezone(ET).date()
    return (_previous_session(day)==previous.event_at.astimezone(ET).date()
            and previous.session_end-previous.event_at<=max_gap
            and q.event_at-q.session_start<=max_gap)


def _event_rows(quotes,contexts,instrument,as_of,provenance,lengths,
                max_gap,feature_version,feature_names,combination_order):
    if (not isinstance(quotes,(list,tuple)) or not 2<=len(quotes)<=100000
            or any(not isinstance(q,VerifiedQuote) for q in quotes)
            or not isinstance(contexts,(list,tuple)) or len(contexts)!=len(quotes)):
        raise ValueError("Bounded ordered quote and context pairs required")
    ids=set()
    rows=[]
    history=""
    last=None
    last_clock=None
    session_index=0
    gaps=0
    missing_context=0
    expected="synthetic" if provenance=="synthetic" else "forward_observation"
    for q,c in zip(quotes,contexts):
        if (q.contract!=instrument or q.instrument_type!="stock"
                or q.session_kind!="regular" or q.provenance!=expected
                or q.available_at>as_of or q.evidence_id in ids
                or (last is not None and (q.feed!=last.feed
                    or q.event_at<=last_clock or q.available_at<=last.available_at))):
            raise ValueError("Mixed, duplicate, future or nonchronological quote evidence")
        ids.add(q.evidence_id)
        clock=q.available_at
        labels={}
        context_record=None
        if c is not None:
            if not isinstance(c,Conditions) or c.version!=feature_version:
                raise ValueError("Mixed or unverified feature version")
            clock=utc(c.available_at)
            if clock>min(as_of,q.event_at+FRESH):
                raise ValueError("Feature state is not known at a fresh decision")
            context_record=c.record(q,clock)
            if set(context_record["labels"])-set(feature_names):
                raise ValueError("Undeclared feature family")
            # Unknown and omitted are not covered-no-event. Only an
            # independently verified explicit state is a discoverable label.
            labels={k:v for k,v in context_record["labels"].items()
                    if v!="unknown"}
        if clock>=q.session_end:
            raise ValueError("Decision clock outside regular session")
        if set(labels)!=set(feature_names):
            missing_context+=1
        continuous=_event_coverage(last,q,max_gap)
        if not continuous:
            gaps+=1
        if last is not None and q.session_start!=last.session_start:
            session_index+=1
        # Never invent a price-movement sequence across a session break.
        if last is None or not continuous or last.session_start!=q.session_start:
            history=""
        else:
            history=(history+movement(last,q))[-max(lengths):]
        for k in lengths:
            if len(history)>=k:
                labels["quote_sequence_"+str(k)]=history[-k:]
        keys=set()
        for size in range(1,min(combination_order,len(labels))+1):
            for pairs in combinations(sorted(labels.items()),size):
                keys.add(tuple(pairs))
        rows.append(dict(quote=q,clock=clock,continuous=continuous,
                         session=session_index,labels=labels,keys=keys,
                         context_record=context_record))
        last,last_clock=q,clock
    return rows,gaps,missing_context


def _match(key,labels):
    # False if any known label contradicts the condition; otherwise unknown
    # if a necessary feature is not available. Unknown is not false.
    unknown=False
    for name,value in key:
        if name not in labels:
            # Sequence warmup/reset is not an observed movement signal.
            # Missing external features, in contrast, remain unknown.
            if name.startswith("quote_sequence_"):
                return False
            unknown=True
        elif labels[name]!=value:
            return False
    return None if unknown else True


def _event_replay(entry_key,exit_key,rows,costs,carry):
    position=None
    entries=Counter()
    episodes=[]
    hold_values={}
    hold_missing=Counter()
    checkpoints={}
    checkpoint_seen=set()
    unresolved=None
    for r in rows:
        q=r["quote"]
        if not r["continuous"] and position is not None:
            unresolved="coverage_gap_while_held"
            break
        if position is None:
            state=_match(entry_key,r["labels"])
            if state is None:
                entries["unknown_entry_observations"]+=1
                continue
            if not state:
                continue
            entries["entry_signals"]+=1
            if min(q.ask_size,q.bid_size)<costs.quantity:
                entries["insufficient_entry_size"]+=1
                continue
            position=r
            checkpoints={}
            checkpoint_seen=set()
            entries["entries"]+=1
            continue
        state=_match(exit_key,r["labels"])
        if state is None:
            # The first potential exit might have been at this point.
            # Do not search a later, more favorable observed price.
            unresolved="exit_condition_unknown"
            break
        if state:
            if q.bid_size<costs.quantity:
                unresolved="insufficient_exit_size"
                break
            elapsed_sessions=r["session"]-position["session"]
            net=(q.bid-position["quote"].ask)*costs.quantity-costs.total-carry*elapsed_sessions
            episodes.append(dict(entry_id=position["quote"].evidence_id,
                                 exit_id=q.evidence_id,estimated_net=str(net),
                                 entry_at=_iso(position["clock"]),exit_at=_iso(r["clock"]),
                                 elapsed_seconds=(r["clock"]-position["clock"]).total_seconds(),
                                 holding_sessions=elapsed_sessions))
            for k,checkpoint in checkpoints.items():
                # Matched exit vs immediate sale at the same decision's
                # bid. Same closing fee cancels; additional carry does not.
                delta=(q.bid-checkpoint["quote"].bid)*costs.quantity-carry*(
                    r["session"]-checkpoint["session"])
                hold_values.setdefault(k,[]).append(delta)
            position=None
            checkpoints={}
            checkpoint_seen=set()
            continue
        entries["hold_decisions"]+=1
        # At most one checkpoint per condition per episode, as in the
        # existing conditional Pi/Ben learning. No repeated-tick weighting.
        for k in r["keys"]:
            if k in checkpoint_seen:
                continue
            checkpoint_seen.add(k)
            if q.bid_size<costs.quantity:
                hold_missing[k]+=1
                continue
            checkpoints[k]=r
    if position is not None and unresolved is None:
        unresolved="open_at_research_boundary"
    if unresolved:
        for k in checkpoints:
            hold_missing[k]+=1
    values=[Decimal(e["estimated_net"]) for e in episodes]
    result=_stats(values)
    complete=not unresolved and not entries["unknown_entry_observations"]
    result.update(entry_condition=dict(entry_key),exit_condition=dict(exit_key),
                  entry_signals=entries["entry_signals"],modeled_entries=entries["entries"],
                  insufficient_entry_size=entries["insufficient_entry_size"],
                  unknown_entry_observations=entries["unknown_entry_observations"],
                  hold_decisions=entries["hold_decisions"],unresolved_reason=unresolved,
                  complete_sample_total_net=result["observed_net"] if complete else None,
                  complete_sample_average_net=result["observed_average_net"] if complete else None,
                  complete_sample_profitable_fraction=result["observed_profitable_fraction"] if complete else None,
                  median_elapsed_seconds=median(e["elapsed_seconds"] for e in episodes) if episodes else None,
                  median_holding_sessions=median(e["holding_sessions"] for e in episodes) if episodes else None,
                  episode_evidence_digest=_id(episodes))
    if position is not None:
        result["unresolved_entry_id"]=position["quote"].evidence_id
    hold=[]
    for k in sorted(set(hold_values)|set(hold_missing)):
        stats=_event_stats(hold_values.get(k,[]))
        stats.update(condition=dict(k),unresolved_pairs=hold_missing[k],
                     expected_incremental_net=(stats["observed_average_net"]
                         if not hold_missing[k] and complete else None),
                     probability_holding_better=(stats["observed_profitable_fraction"]
                         if not hold_missing[k] and complete else None))
        hold.append(stats)
    result["hold_vs_sell"]=hold
    return result


def discover_events(quotes,contexts,*,instrument,scope_id,provenance,as_of,costs,
                    carry_per_session,lengths,max_gap,feature_version,feature_names,
                    combination_order,min_occurrences,min_completed,top=25,max_work=10_000_000):
    """Discover entry/exit conditions and incremental hold value at fresh events.

    Quotes are independently verified observations in receipt order; each
    optional Conditions object is the existing point-in-time evidence
    interface. Feature labels may describe a pattern, daily state, news or
    rumor classification, but this function does not authenticate news or
    infer that missing coverage means no event. All observed single and
    combined label conditions within the declared search are compared.
    Entry buys at the observed ask; exit sells at the first matching later
    bid, with explicit costs. Duration is an outcome, not a gate. Scope must
    be a development-only complete capture interval for one unchanged stock
    listing, without unmodeled distributions/corporate actions. Modeled
    results do not grant overnight permission or authorize any trade.
    """
    if (not isinstance(instrument,EquityInstrument) or instrument.category!="US_STOCK"
            or not isinstance(scope_id,str) or not scope_id.strip()
            or provenance not in ("historical_development","synthetic")
            or not isinstance(costs,CostEstimate)
            or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
            or not isinstance(lengths,(list,tuple)) or not lengths
            or any(type(k) is not int or not 1<=k<=12 for k in lengths)
            or len(set(lengths))!=len(lengths)
            or not isinstance(feature_version,str) or not feature_version.strip()
            or not isinstance(feature_names,(list,tuple)) or len(feature_names)>16
            or any(not isinstance(k,str) or not k.strip() or k.startswith("quote_sequence_")
                   for k in feature_names)
            or len(set(feature_names))!=len(feature_names)
            or type(combination_order) is not int or not 1<=combination_order<=2
            or any(type(k) is not int or k<1 for k in (min_occurrences,min_completed,top,max_work))
            or top>1000 or max_work>100_000_000):
        raise ValueError("Explicit bounded conditional stock research policy required")
    as_of=utc(as_of)
    carry=_decimal(carry_per_session)
    lengths=sorted(lengths)
    rows,gaps,missing_context=_event_rows(quotes,contexts,instrument,as_of,provenance,
                           lengths,max_gap,feature_version,feature_names,combination_order)
    counts=Counter(k for r in rows for k in r["keys"])
    supported=sorted(k for k,n in counts.items() if n>=min_occurrences)
    config=dict(scope_id=scope_id,as_of=_iso(as_of),costs=costs.record(),
                carry_per_session=str(carry),lengths=lengths,
                max_gap_seconds=max_gap.total_seconds(),feature_version=feature_version,
                feature_names=sorted(feature_names),combination_order=combination_order,
                min_occurrences=min_occurrences,min_completed=min_completed,top=top,max_work=max_work)
    result=dict(version=VERSION,research_dimension="event_conditional_stock",
                instrument=instrument.instrument,provenance=provenance,
                configuration=config,research_id=_id([VERSION,"event",config,
                    [[r["quote"].record(),r["context_record"]] for r in rows]]),
                observations=len(rows),sessions=rows[-1]["session"]+1,
                coverage_gaps=gaps,unknown_feature_observations=missing_context,
                observed_conditions=len(counts),supported_conditions=len(supported),
                candidate_pairs=len(supported)**2,evaluated_pairs=0,
                ranked=[],incomplete_examples=[],incomplete_pairs=0,insufficient_pairs=0,
                actual_fills=False,order_authorized=False,method_selected=False,
                independent_validation=False,modeled_quote_results=True)
    if not supported:
        return dict(result,status="insufficient_condition_support")
    # Include checkpoint work, not just pair count. Fail visibly rather
    # than silently truncating or prioritizing preconceived rules.
    if len(rows)*len(supported)**2*max(len(r["keys"]) for r in rows)>max_work:
        return dict(result,status="work_bound_exceeded")
    ranked=[]
    for a,b in product(supported,repeat=2):
        row=_event_replay(a,b,rows,costs,carry)
        result["evaluated_pairs"]+=1
        if row["complete_sample_total_net"] is None:
            result["incomplete_pairs"]+=1
            if len(result["incomplete_examples"])<top:
                result["incomplete_examples"].append(row)
        elif row["completed"]<min_completed:
            result["insufficient_pairs"]+=1
        else:
            ranked.append(row)
    ranked.sort(key=lambda r:(-Decimal(r["complete_sample_total_net"]),
                              Decimal(r["closed_trade_drawdown"]),-r["completed"],
                              _context_key(r["entry_condition"].items()),
                              _context_key(r["exit_condition"].items())))
    return dict(result,status="exploratory_ranked" if ranked else "no_complete_supported_rule",
                rankable_pairs=len(ranked),ranked=ranked[:top])


def run_payload(data):
    """Local verified development export, not a provider parser or verifier."""
    instrument=EquityInstrument(**data["instrument"])
    provenance=data["provenance"]
    def parse(t):
        return utc(datetime.fromisoformat(t))
    quotes=[VerifiedQuote(instrument,row["feed"],row["evidence_id"],parse(row["event_at"]),
              parse(row["available_at"]),row["bid"],row["ask"],row["bid_size"],row["ask_size"],
              row["delay_minutes"],"synthetic" if provenance=="synthetic" else "forward_observation")
              for row in data["quotes"]]
    as_of=parse(data["as_of"])
    if provenance!="synthetic" and as_of>datetime.now(timezone.utc):
        raise ValueError("Future development evidence boundary")
    common=dict(instrument=instrument,scope_id=data["scope_id"],provenance=provenance,
                as_of=as_of,costs=CostEstimate(**data["costs"]))
    if data.get("research_dimension")=="event_conditional_stock":
        contexts=[None if row is None else Conditions(row["version"],
                    tuple(sorted(row["labels"].items())),tuple(row["evidence_ids"]),
                    row["reference_id"],parse(row["available_at"])) for row in data["contexts"]]
        search=dict(data["search"])
        search["max_gap"]=timedelta(seconds=search.pop("max_gap_seconds"))
        return discover_events(quotes,contexts,**common,**search)
    if data.get("research_dimension","daily_pattern_comparator")!="daily_pattern_comparator":
        raise ValueError("Unknown stock research dimension")
    closes=[Observation(instrument.instrument,data["daily_feed"],data["daily_price_basis"],
              "regular",row["session"],parse(row["event_at"]),parse(row["available_at"]),
              row["price"],row["observation_id"]) for row in data["closes"]]
    return discover(closes,quotes,**common,**data["search"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verified_development_export",type=Path)
    args=parser.parse_args()
    data=json.loads(args.verified_development_export.read_text(encoding="utf-8-sig"))
    print(json.dumps(run_payload(data),allow_nan=False))


if __name__=="__main__":
    main()
