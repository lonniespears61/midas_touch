"""Pi/Ben exploratory entry/exit sequence research on verified quote events.

No fixed holding target, no retrospective forecasts, no order path. These
are descriptive historical quote outcomes, not paper fills or calibrated
predictions. A later independent evaluation must freeze the discovered rule.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from itertools import product
from statistics import median

from midas_core.trade_opportunity import VerifiedQuote, CostEstimate, _id
from midas_core.trade_opportunity_bridge import read_snapshot_window, MAX_ROWS
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc

VERSION="observed-entry-exit-sequence.v1"
MAX_CANDIDATES=64
MAX_PATTERN=4
STATES=frozenset("UDFX")


@dataclass(frozen=True)
class Pattern:
    entry: str
    exit: str

    def __post_init__(self):
        for p in (self.entry,self.exit):
            if (not isinstance(p,str) or not 1<=len(p)<=MAX_PATTERN
                    or not set(p)<=STATES):
                raise ValueError("Explicit bounded movement sequence required")

    @property
    def name(self):
        return self.entry+"/"+self.exit


def directional_grid():
    """Symmetric exploratory grid, not a selected or approved strategy.

    Exhaustively pair all one/two consecutive U/D observations. No assumption
    that rising prices make better entries or falling prices better exits.
    F/X are available to explicitly specified later experimental candidates.
    """
    sequences=["".join(p) for n in (1,2) for p in product("UD",repeat=n)]
    return tuple(Pattern(a,b) for a in sequences for b in sequences)


def movement(previous,current):
    """Two-sided price movement; no midpoint, volume or trade-flow inference."""
    if current.bid>previous.bid and current.ask>previous.ask:
        return "U"
    if current.bid<previous.bid and current.ask<previous.ask:
        return "D"
    if current.bid==previous.bid and current.ask==previous.ask:
        return "F"
    return "X"


def _net(entry,exit,costs):
    factor=Decimal(entry.contract.multiplier*costs.quantity)
    return (exit.bid-entry.ask)*factor-costs.total


def _same_market(q):
    return (q.contract,q.feed,q.provenance,q.session_kind,q.session_start,q.session_end)


def _result(pattern, quotes, costs, gap):
    previous=None
    history=""
    after_entry=""
    entry=None
    counts=Counter()
    closed=[]
    unresolved=None
    for q in quotes:
        if previous is None:
            previous=q
            continue
        if q.event_at-previous.event_at>gap or q.event_at<=previous.available_at:
            counts["sequence_breaks"]+=1
            history=""
            after_entry=""
            if entry is not None:
                # No assumption that an open position disappeared in a gap.
                unresolved=dict(reason="gap_while_open",entry=entry.record(),
                                last_known=previous.record())
                break
            previous=q
            continue
        state=movement(previous,q)
        previous=q
        if entry is not None:
            after_entry=(after_entry+state)[-MAX_PATTERN:]
            if not after_entry.endswith(pattern.exit):
                continue
            counts["exit_signals"]+=1
            if q.bid_size<costs.quantity:
                # Do not skip the first exit signal to find a better price.
                unresolved=dict(reason="insufficient_exit_size",entry=entry.record(),
                                exit_signal=q.record())
                break
            net=_net(entry,q,costs)
            closed.append(dict(entry=entry.record(),exit=q.record(),
                               estimated_net=str(net),
                               event_holding_seconds=(q.event_at-entry.event_at).total_seconds(),
                               receipt_holding_seconds=(q.available_at-entry.available_at).total_seconds()))
            entry=None
            after_entry=""
            history=""  # next candidate needs new movement, no overlapping position
            continue
        history=(history+state)[-MAX_PATTERN:]
        if not history.endswith(pattern.entry):
            continue
        counts["entry_signals"]+=1
        if q.ask_size<costs.quantity or q.bid_size<costs.quantity:
            counts["insufficient_entry_size"]+=1
            continue
        entry=q
        counts["modeled_entries"]+=1
        history=""
        after_entry=""
    if entry is not None and unresolved is None:
        unresolved=dict(reason="no_observed_exit_before_window_end",
                        entry=entry.record(),last_known=previous.record())
    nets=[Decimal(x["estimated_net"]) for x in closed]
    wins=sum(x>0 for x in nets)
    losses=sum(x<0 for x in nets)
    durations=[x["receipt_holding_seconds"] for x in closed]
    # Incomplete episodes are never assumed to be zero or discarded as losses
    # or wins. Suppress overall expectancy if any outcome remains unknown.
    complete=unresolved is None
    return dict(pattern=pattern.name,entry_pattern=pattern.entry,exit_pattern=pattern.exit,
                entry_signals=counts["entry_signals"],modeled_entries=counts["modeled_entries"],
                insufficient_entry_size=counts["insufficient_entry_size"],
                exit_signals=counts["exit_signals"],sequence_breaks=counts["sequence_breaks"],
                completed=len(closed),unresolved=unresolved,
                positive= wins,negative=losses,flat=len(nets)-wins-losses,
                observed_closed_net=str(sum(nets,Decimal(0))),
                closed_only_profitable_fraction=str(Decimal(wins)/len(nets)) if nets else None,
                closed_only_average_net=str(sum(nets)/len(nets)) if nets else None,
                complete_sample_profitable_fraction=str(Decimal(wins)/len(nets)) if nets and complete else None,
                complete_sample_average_net=str(sum(nets)/len(nets)) if nets and complete else None,
                observed_min_net=str(min(nets)) if nets else None,
                observed_max_net=str(max(nets)) if nets else None,
                holding_seconds=dict(minimum=min(durations),median=median(durations),maximum=max(durations)) if durations else None,
                research_status="incomplete" if not complete else ("observed" if nets else "no_completed_episodes"),
                episodes=closed)


def research(quotes, *, patterns, costs, max_gap, start, end, exit_cutoff):
    """Describe explicit candidates within one verified exact-instrument session.

    Only receipts in [start,end) are used; end is the observation/evaluation
    boundary, not a trade exit rule. Entry/exit use only observed directional
    states available at that quote's receipt. The first matching subsequent
    exit is graded ask-to-bid with explicit costs. No price chosen from future
    extrema. A missing or illiquid exit leaves an unresolved episode and stops
    that candidate for the session. Gap bound is a data continuity rule,
    not a holding target. No independent validation or selection implied.
    """
    if (not isinstance(quotes,(list,tuple)) or len(quotes)>MAX_ROWS
            or not isinstance(patterns,(list,tuple)) or not 1<=len(patterns)<=MAX_CANDIDATES
            or any(not isinstance(p,Pattern) for p in patterns)
            or len(set(patterns))!=len(patterns)
            or not isinstance(costs,CostEstimate)
            or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)):
        raise ValueError("Explicit bounded sequence research policy required")
    start,end,cutoff=utc(start),utc(end),utc(exit_cutoff)
    if not start<end<=cutoff:
        raise ValueError("Research boundary must precede verified exit cutoff")
    rows=sorted(quotes,key=lambda q:q.event_at) if all(isinstance(q,VerifiedQuote) for q in quotes) else None
    if rows is None:
        raise ValueError("Verified quote observations required")
    if rows:
        market=_same_market(rows[0])
        if (any(_same_market(q)!=market for q in rows)
                or not rows[0].session_start<=start<end<=cutoff<=rows[0].session_end
                or any(not start<=q.event_at<=q.available_at<end for q in rows)
                or len({q.evidence_id for q in rows})!=len(rows)
                or any(a.event_at>=b.event_at or a.available_at>=b.available_at
                       for a,b in zip(rows,rows[1:]))):
            raise ValueError("Mixed market, duplicate, out-of-window or nonchronological evidence")
    results=[_result(p,rows,costs,max_gap) for p in patterns]
    config=dict(version=VERSION,patterns=[p.name for p in patterns],
                costs=costs.record(),gap_seconds=max_gap.total_seconds(),
                start=_iso(start),end=_iso(end),exit_cutoff=_iso(cutoff))
    return dict(research_id=_id([config,[q.record() for q in rows]]),configuration=config,
                instrument=rows[0].contract.instrument if rows else None,
                instrument_type=rows[0].instrument_type if rows else None,
                provenance="historical_quote_research",
                input_provenance=rows[0].provenance if rows else None,
                quotes=len(rows),results=results,method_selected=False,
                independent_validation=False,actual_fills=False,order_authorized=False,
                retrospective_forecasts=False,
                status="exploratory_only" if rows else "insufficient_evidence")


def research_captured(source,scope,*,patterns,costs,max_gap,start,end,exit_cutoff,
                      clock=None):
    """Consume existing collector data through its shared bounded reader.

    Scope is independently verified by the caller. Historical receipt times
    remain unchanged. Caller supplies an authorized development-only session
    window (not reserved outcomes). A known conflicting event conservatively
    prevents sequence inference; missing data cannot be interpolated.
    """
    now=utc(clock() if clock is not None else datetime.now(timezone.utc))
    start,end=utc(start),utc(end)
    if end>now:
        raise ValueError("Cannot research a future window")
    coverage,events,_=read_snapshot_window(source,scope,start=start,
                                         as_of=now,synthetic=clock is not None,
                                         receipt_end=end-timedelta(microseconds=1))
    report=dict(coverage=coverage,research=None,order_authorized=False,
                actual_fills=False,method_selected=False)
    if coverage["status"]!="snapshot_window_read":
        report["status"]=coverage["status"]
        return report
    if coverage["excluded"].get("conflicting_quote_event",0):
        report["status"]="conflicting_events_require_reconciliation"
        return report
    rows=[q for q in events.values() if start<=q.event_at<=q.available_at<end]
    report["research"]=research(rows,patterns=patterns,costs=costs,max_gap=max_gap,
                                start=start,end=end,exit_cutoff=exit_cutoff)
    report["status"]=report["research"]["status"]
    return report
