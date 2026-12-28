"""Discover and rank observed quote entry/exit combinations, research only.

Reuse the strict existing exact-instrument session replay and verified capture
reader. Never treat a directional candle result as option profit, pool contracts,
choose a future best exit, or represent modeled quote returns as actual fills.
"""
import argparse
from collections import Counter
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from itertools import product
import json
from pathlib import Path

from midas_core.trade_pattern_research import (
    Pattern,movement,research,MAX_PATTERN,MAX_CANDIDATES,_same_market,
)
from midas_core.trade_opportunity import VerifiedQuote,CostEstimate,_id
from midas_core.trade_opportunity_bridge import read_snapshot_window,MAX_ROWS
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc

VERSION="observed-quote-profit-discovery.v1"


def _lengths(values):
    if (not isinstance(values,(tuple,list)) or not values
            or any(type(v) is not int or not 1<=v<=MAX_PATTERN for v in values)
            or len(set(values))!=len(values)):
        raise ValueError("Explicit distinct supported quote pattern lengths required")
    return sorted(values)


def _summary(row,costs,multiplier):
    # Drawdown over chronological modeled closed trades only. Open/unresolved
    # exposure and intratrade drawdown are NOT represented by this number.
    total=peak=drawdown=Decimal(0)
    exposure=[]
    for episode in row["episodes"]:
        total+=Decimal(episode["estimated_net"])
        peak=max(peak,total)
        drawdown=max(drawdown,peak-total)
        exposure.append(Decimal(episode["entry"]["ask"])*multiplier*costs.quantity+costs.total)
    result={k:v for k,v in row.items() if k not in ("episodes","unresolved")}
    unresolved=row["unresolved"]
    if unresolved:
        exposure.append(Decimal(unresolved["entry"]["ask"])*multiplier*costs.quantity+costs.total)
    result.update(unresolved_count=int(unresolved is not None),
                  unresolved_reason=unresolved["reason"] if unresolved else None,
                  closed_trade_drawdown=str(drawdown),
                  max_modeled_purchase_plus_costs=str(max(exposure)) if exposure else None,
                  episode_evidence_digest=_id(row["episodes"]),
                  complete_sample_total_net=row["observed_closed_net"] if not unresolved else None)
    return result


def discover(quotes,*,costs,max_gap,start,end,exit_cutoff,lengths,
             min_occurrences,min_completed,top=25,max_work=50_000_000):
    """Enumerate observed suffixes of both entry and exit candidates.

    Screen only by observed occurrence count, then replay EVERY surviving pair
    in bounded batches through existing causal nonoverlapping trade research.
    An observed suffix count is not a count of completed trades. Work bounds
    fail explicitly rather than silently selecting a favored subset.
    """
    lengths=_lengths(lengths)
    if (not isinstance(quotes,(tuple,list)) or len(quotes)>MAX_ROWS
            or any(not isinstance(q,VerifiedQuote) for q in quotes)
            or not isinstance(costs,CostEstimate)
            or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
            or any(type(v) is not int or v<1 for v in (min_occurrences,min_completed,top,max_work))
            or top>1000 or max_work>200_000_000):
        raise ValueError("Explicit bounded quote discovery policy required")
    start,end,cutoff=map(utc,(start,end,exit_cutoff))
    if not start<end<=cutoff:
        raise ValueError("Invalid discovery window")
    rows=sorted(quotes,key=lambda q:q.event_at)
    if rows:
        market=_same_market(rows[0])
        if (any(_same_market(q)!=market for q in rows)
                or not rows[0].session_start<=start<end<=cutoff<=rows[0].session_end
                or any(not start<=q.event_at<=q.available_at<end for q in rows)
                or len({q.evidence_id for q in rows})!=len(rows)
                or any(a.event_at>=b.event_at or a.available_at>=b.available_at
                       for a,b in zip(rows,rows[1:]))):
            raise ValueError("Mixed identity, duplicate or nonchronological quote evidence")
    counts=Counter()
    history=""
    breaks=0
    for a,b in zip(rows,rows[1:]):
        if b.event_at-a.event_at>max_gap or b.event_at<=a.available_at:
            history=""
            breaks+=1
            continue
        history=(history+movement(a,b))[-max(lengths):]
        for n in lengths:
            if len(history)>=n:
                counts[history[-n:]]+=1
    supported=sorted(p for p,n in counts.items() if n>=min_occurrences)
    candidate_count=len(supported)**2
    config=dict(lengths=lengths,min_occurrences=min_occurrences,min_completed=min_completed,
                top=top,max_work=max_work,start=_iso(start),end=_iso(end),
                exit_cutoff=_iso(cutoff),gap_seconds=max_gap.total_seconds(),costs=costs.record())
    result=dict(version=VERSION,research_id=_id([VERSION,config,[q.record() for q in rows]]),
                configuration=config,instrument=rows[0].contract.instrument if rows else None,
                instrument_type=rows[0].instrument_type if rows else None,
                input_provenance=rows[0].provenance if rows else None,
                quote_count=len(rows),sequence_breaks=breaks,
                observed_sequences=len(counts),supported_sequences=len(supported),
                candidate_pairs=candidate_count,evaluated_pairs=0,ranked=[],
                incomplete_examples=[],incomplete_pairs=0,insufficient_pairs=0,
                actual_fills=False,order_authorized=False,method_selected=False,
                independent_validation=False,modeled_quote_results=True)
    if not supported:
        result["status"]="insufficient_sequence_support"
        return result
    if candidate_count*len(rows)>max_work:
        result["status"]="work_bound_exceeded"
        return result
    ranked=[]
    incomplete=[]
    batch=[]

    def evaluate():
        report=research(rows,patterns=batch,costs=costs,max_gap=max_gap,
                        start=start,end=end,exit_cutoff=cutoff)
        for row in report["results"]:
            summary=_summary(row,costs,rows[0].contract.multiplier)
            result["evaluated_pairs"]+=1
            if row["unresolved"] is not None:
                result["incomplete_pairs"]+=1
                if len(incomplete)<top:
                    incomplete.append(summary)
            elif row["completed"]<min_completed:
                result["insufficient_pairs"]+=1
            else:
                ranked.append(summary)
    for entry,exit in product(supported,repeat=2):
        batch.append(Pattern(entry,exit))
        if len(batch)==MAX_CANDIDATES:
            evaluate()
            batch=[]
    if batch:
        evaluate()
    # Compare complete samples on the SAME scope, costs, size and time window.
    # Total modeled net incorporates frequency. Keep expectancy and downside
    # visible; a positive rank is exploratory, not a calibrated prediction.
    ranked.sort(key=lambda r:(-Decimal(r["complete_sample_total_net"]),
                              Decimal(r["closed_trade_drawdown"]),
                              -r["completed"],r["pattern"]))
    result.update(status="exploratory_ranked" if ranked else "no_complete_supported_rule",
                  ranked=ranked[:top],rankable_pairs=len(ranked),
                  incomplete_examples=incomplete)
    return result


def discover_captured(source,scope,*,start,end,exit_cutoff,costs,max_gap,lengths,
                      min_occurrences,min_completed,top=25,max_work=50_000_000,clock=None):
    """Read an independently verified, authorized development window once."""
    now=utc(clock() if clock is not None else datetime.now(timezone.utc))
    start,end=utc(start),utc(end)
    if not start<end<=now:
        raise ValueError("Completed historical development window required")
    coverage,events,_=read_snapshot_window(source,scope,start=start,as_of=now,
                 synthetic=clock is not None,receipt_end=end-timedelta(microseconds=1))
    result=dict(coverage=coverage,discovery=None,actual_fills=False,
                order_authorized=False,method_selected=False)
    if coverage["status"]!="snapshot_window_read":
        return dict(result,status=coverage["status"])
    # Only known identical repeat captures may be silently deduplicated.
    # Invalid or conflicting observations leave unresolved coverage; do not
    # generate a full-window profit ranking by stepping over them.
    if any(v for k,v in coverage["excluded"].items() if k!="repeated_quote_event"):
        return dict(result,status="capture_evidence_gaps_require_review")
    rows=[q for q in events.values() if start<=q.event_at<=q.available_at<end]
    if len(rows)!=len(events):
        return dict(result,status="event_outside_research_window")
    result["discovery"]=discover(rows,costs=costs,max_gap=max_gap,start=start,end=end,
             exit_cutoff=exit_cutoff,lengths=lengths,min_occurrences=min_occurrences,
             min_completed=min_completed,top=top,max_work=max_work)
    result["status"]=result["discovery"]["status"]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collector",type=Path)
    parser.add_argument("verified_development_manifest",type=Path,
                        help="Existing independently verified pattern-session manifest, development scopes ONLY")
    parser.add_argument("--lengths",nargs="+",type=int,required=True)
    parser.add_argument("--min-occurrences",type=int,required=True)
    parser.add_argument("--min-completed",type=int,required=True)
    parser.add_argument("--top",type=int,default=25)
    parser.add_argument("--max-work",type=int,default=50_000_000)
    args=parser.parse_args()
    # Reuse the existing verified identity/cost/cutoff manifest parser; the
    # manifest's preselected patterns are not used for this discovery.
    from midas_core.pattern_learning_service import load_plans
    for scope,kw,_ in load_plans(args.verified_development_manifest).values():
        try:
            r=discover_captured(args.collector,scope,start=kw["start"],
                    end=kw["exit_cutoff"],exit_cutoff=kw["exit_cutoff"],
                    costs=kw["costs"],max_gap=kw["max_gap"],lengths=args.lengths,
                    min_occurrences=args.min_occurrences,min_completed=args.min_completed,
                    top=args.top,max_work=args.max_work)
        except (ValueError,FileNotFoundError):
            # A failed scope does not prevent independent eligible scopes.
            r=dict(status="scope_or_window_unavailable",actual_fills=False,
                   order_authorized=False,method_selected=False)
        print(json.dumps(dict(scope_verification_id=scope.verification_id,
                             **r),allow_nan=False),flush=True)


if __name__=="__main__":
    main()
