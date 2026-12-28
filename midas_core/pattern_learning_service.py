"""Opt-in session plans for the existing observation-only learning service.

No automatic instrument admission, broker queries, scheduler or new process.
A trusted deployment owner supplies independently verified local plans.
"""
from datetime import datetime,timedelta
import json
from pathlib import Path

from midas_core.ben_learning import link_pattern_decision,pattern_feedback
from midas_core.pattern_learning_cycle import PatternLearningCycle,MAX_QUANTITIES
from midas_core.entry_selection import compare_entry_alternatives,MAX_ALTERNATIVES
from midas_core.holding_review import review_inventory
from midas_core.trade_opportunity import _id
from midas_core.trade_opportunity import EquityInstrument,OptionContract,CostEstimate
from midas_core.trade_opportunity_bridge import SnapshotScope,FEED
from midas_core.trade_pattern_research import Pattern
from midas_core.pattern_profit_learning import ContextTrigger,ContextExit,ContextExitPattern,HoldingCandidate,MAX_PROFILES,validate_continuation,adjacent_market
from midas_core.prospective_outcome_ledger import _iso,_json
from midas_core.market_archive import cutoff
from midas_core.equity_learning_sessions import equity_windows
from midas_core.session_calendar import ET
from midas_core.pythagoras import utc

MAX_PLANS=16
MAX_CONFIG_BYTES=262144
VERSION="pattern-learning-service.v1"


def _instant(value):
    return utc(datetime.fromisoformat(value))


def _plan(row):
    if not isinstance(row,dict):
        raise ValueError("Expected explicit verified session plan")
    required={"instrument","provider_instrument_id","valid_from","verified_at",
              "verification_id","size_unit","session_kind","start","exit_cutoff",
              "patterns","costs","max_gap_seconds","window_sessions","min_support"}
    if not required<=row.keys() or row.keys()-required-{"session_policy","quantity_costs","continuation"}:
        raise ValueError("Incomplete or unknown pattern session plan fields")
    item=row["instrument"]
    if not isinstance(item,dict):
        raise ValueError("Explicit instrument identity required")
    if item.get("category")=="US_OPTION":
        if set(item)!={"category","symbol","underlying","expiration","strike","right","multiplier"}:
            raise ValueError("Exact option metadata required")
        instrument=OptionContract(item["symbol"],item["underlying"],
                    datetime.strptime(item["expiration"],"%Y-%m-%d").date(),
                    item["strike"],item["right"],item["multiplier"])
    else:
        if set(item)!={"category","symbol","security_id"}:
            raise ValueError("Exact equity listing identity required")
        instrument=EquityInstrument(item["symbol"],item["category"],item["security_id"])
    scope=SnapshotScope(instrument,row["provider_instrument_id"],_instant(row["valid_from"]),
                        _instant(row["verified_at"]),row["verification_id"],row["size_unit"],
                        row.get("session_policy"))
    start,end=map(_instant,(row["start"],row["exit_cutoff"]))
    windows=equity_windows(start.astimezone(ET).date(),scope.session_policy)
    bounds=windows.get(row["session_kind"])
    if (not bounds or not bounds[0]<=start<end<=bounds[1]
            or start<utc(scope.valid_from)
            or scope.category=="US_OPTION" and (
                instrument.expiration!=start.astimezone(ET).date()
                or instrument.multiplier!=100 or instrument.underlying!="SPY"
                or row["session_kind"]!="regular" or scope.session_policy is not None)):
        raise ValueError("Invalid verified session or cutoff")
    if (not isinstance(row["patterns"],list) or not 1<=len(row["patterns"])<=64):
        raise ValueError("Explicit bounded candidate cohort required")
    candidates=[]
    for p in row["patterns"]:
        if not isinstance(p,dict):
            raise ValueError("Explicit candidate object required")
        exit_rule=p.get("exit")
        if isinstance(exit_rule,dict):
            if (set(exit_rule)!={"feature_version","labels","lookback_seconds"}
                    or not isinstance(exit_rule["labels"],dict)):
                raise ValueError("Explicit contextual exit definition required")
            exit_rule=ContextExit(exit_rule["feature_version"],tuple(exit_rule["labels"].items()),
                                  exit_rule["lookback_seconds"])
        if set(p)=={"hold_condition","exit","incremental_cost"}:
            if scope.category=="US_OPTION":
                raise ValueError("Independent holding candidates require stock evidence")
            candidates.append(HoldingCandidate(p["hold_condition"],exit_rule,p["incremental_cost"]))
        elif set(p)=={"entry","exit"}:
            candidates.append(ContextExitPattern(p["entry"],exit_rule) if isinstance(exit_rule,ContextExit)
                              else Pattern(p["entry"],exit_rule))
        elif set(p)=={"feature_version","labels","lookback_seconds","exit"} and isinstance(p["labels"],dict):
            candidates.append(ContextTrigger(p["feature_version"],tuple(p["labels"].items()),
                                             p["lookback_seconds"],exit_rule))
        else:
            raise ValueError("Unknown candidate definition")
    patterns=tuple(candidates)
    if len(set(patterns))!=len(patterns):
        raise ValueError("Duplicate pattern candidate")
    if (not isinstance(row["costs"],dict) or set(row["costs"])!=
            {"version","quantity","fees","slippage","allocated_operating"}):
        raise ValueError("Explicit versioned cost estimate required")
    costs=CostEstimate(**row["costs"])
    extra=row.get("quantity_costs",[])
    if (not isinstance(extra,list) or len(extra)>=MAX_QUANTITIES
            or any(not isinstance(c,dict) or set(c)!=set(row["costs"]) for c in extra)):
        raise ValueError("Explicit bounded extra quantity costs required")
    quantity_costs=tuple(CostEstimate(**c) for c in extra)
    if len(patterns)*(1+len(quantity_costs))>MAX_PROFILES:
        raise ValueError("Quantity/pattern cohort exceeds existing episode bound")
    if len({c.quantity for c in (costs,*quantity_costs)})!=1+len(quantity_costs):
        raise ValueError("Duplicate quantity alternative")
    gap,window,minimum=(row[k] for k in ("max_gap_seconds","window_sessions","min_support"))
    if (type(gap) is not int or not 1<=gap<=1800 or type(window) is not int
            or not 1<=window<=90 or type(minimum) is not int or not 1<=minimum<=10000):
        raise ValueError("Explicit bounded continuity and support policy required")
    key=(scope.category,scope.symbol,row["session_kind"],_iso(bounds[0]))
    kwargs=dict(session_kind=row["session_kind"],start=start,exit_cutoff=end,
        patterns=patterns,costs=costs,max_gap=timedelta(seconds=gap),
        window_sessions=window,min_support=minimum)
    if quantity_costs:
        kwargs["quantity_costs"]=quantity_costs
    if "continuation" in row:
        if (scope.category not in ("US_STOCK","US_ETF") or row["session_kind"]!="regular"
                or scope.session_policy is not None or end!=bounds[1]
                or not all(isinstance(p,HoldingCandidate) for p in patterns)):
            raise ValueError("Continuation requires regular stock holding-only plans")
        kwargs["continuation"]=validate_continuation(row["continuation"])
    return key,scope,kwargs,bounds[1]


def load_plans(path):
    """Parse an explicit local manifest; labels do not authenticate verification."""
    path=Path(path)
    with path.open("rb") as f:
        raw=f.read(MAX_CONFIG_BYTES+1)
    if len(raw)>MAX_CONFIG_BYTES:
        raise ValueError("Oversized pattern manifest")
    data=json.loads(raw.decode("utf-8-sig"))
    if (not isinstance(data,dict) or set(data)!={"version","mode","plans"}
            or data["version"]!=VERSION or data["mode"]!="observation_only"
            or not isinstance(data["plans"],list) or not 1<=len(data["plans"])<=MAX_PLANS):
        raise ValueError("Explicit bounded observation-only session manifest required")
    result={}
    for row in data["plans"]:
        key,scope,kwargs,end=_plan(row)
        if key in result:
            raise ValueError("Duplicate instrument/session plan")
        result[key]=(scope,kwargs,end)
    # Freeze continuation only between matching adjacent sessions. A
    # missing or different next plan ends the bounded experiment unresolved.
    markets={}
    for scope,kw,end in result.values():
        if "continuation" in kw:
            bounds=equity_windows(kw["start"].astimezone(ET).date(),scope.session_policy)["regular"]
            market=_json([scope.instrument.instrument,FEED,"regular",*map(_iso,bounds[:2])])
            markets[market]=(scope,kw)
    for market,(scope,kw) in markets.items():
        successor=adjacent_market(market)
        other=markets.get(successor)
        if other is not None:
            next_scope,next_kw=other
            if (next_scope.provider_instrument_id==scope.provider_instrument_id
                    and next_scope.size_unit==scope.size_unit
                    and next_kw["start"]==_instant(json.loads(successor)[3])
                    and utc(next_scope.verified_at)<=next_kw["start"]
                    and all(next_kw.get(k)==kw.get(k) for k in
                            ("continuation","patterns","costs","quantity_costs",
                             "max_gap","window_sessions","min_support"))):
                kw["next_market"]=successor
    return result


class PatternLearningService:
    """Called by the existing learner loop; no separate worker.

    Plans are fixed during this process. Never silently swap scope, policy,
    or skip unfinished streams after a restart. Future session plans wait
    until their start and verification clock. Old retained plans can grade
    existing forecasts but cannot create historical ones.
    """
    def __init__(self,ledger,source,manifest):
        self.ledger,self.source=ledger,source
        self.plans=load_plans(manifest)
        self.cycles={}
        self.last_prune=None
        if sum(1+len(kw.get("quantity_costs",())) for _,kw,_ in self.plans.values())>MAX_ALTERNATIVES:
            raise ValueError("Bounded total quantity alternatives required")
        self.ledger.db.execute("""CREATE TABLE IF NOT EXISTS pattern_entry_batches(
            id TEXT PRIMARY KEY,evaluated_at TEXT NOT NULL,payload TEXT NOT NULL)""")
        # Existing unfinished scopes must remain represented after restart.
        if ledger.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pattern_cycle_streams'").fetchone():
            for encoded,state in ledger.db.execute("SELECT configuration,state FROM pattern_cycle_streams"):
                state=json.loads(state)
                if state["ended"]:
                    continue
                cfg=json.loads(encoded)
                market=json.loads(cfg["market"])
                matched=False
                for scope,kw,end in self.plans.values():
                    if (scope.instrument.instrument==market[0]
                        and kw["session_kind"]==market[2]
                        and _iso(end)==market[4]):
                        matched=True
                        break
                if not matched:
                    raise ValueError("Unfinished pattern stream missing from manifest")
        if ledger.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pattern_episodes'").fetchone():
            pending=ledger.db.execute("""SELECT DISTINCT json_extract(payload,'$.awaiting_market')
                FROM pattern_episodes WHERE status='open' AND json_extract(payload,'$.awaiting_market') IS NOT NULL""")
            for (encoded,) in pending:
                market=json.loads(encoded)
                if not any(scope.instrument.instrument==market[0] and kw["session_kind"]==market[2]
                           and _iso(end)==market[4] and "continuation" in kw
                           for scope,kw,end in self.plans.values()):
                    raise ValueError("Pending stock continuation missing from manifest")

    def tick(self,*,news_coverage=None,conditions=None,decision_context=None,candidate_context=None,
             inventory_context=None):
        if candidate_context is not None and (not callable(candidate_context) or decision_context is not None):
            raise ValueError("Use one verified context callback")
        if decision_context is not None and any(kw.get("quantity_costs") for _,kw,_ in self.plans.values()):
            raise ValueError("Multi-quantity decision review requires candidate_context")
        if inventory_context is not None and (not callable(inventory_context) or candidate_context is None):
            raise ValueError("Whole-inventory review requires verified batch context")
        now=utc(self.ledger.clock())
        candidates=[]
        boundary=_instant(cutoff(now))
        reports=[]
        blocked=set()
        for key,(scope,kw,end) in sorted(self.plans.items(),key=lambda item:item[1][1]["start"]):
            if scope.instrument.instrument in blocked:
                continue
            if kw["start"]<boundary:
                if end>=boundary:
                    raise ValueError("Session plan crosses expired evidence boundary")
                continue
            if kw["start"]>now or utc(scope.verified_at)>now:
                continue
            if key not in self.cycles:
                self.cycles[key]=PatternLearningCycle(self.ledger,self.source,scope,**kw)
            # Finished streams return a lightweight status and no further reads.
            kwargs=dict(news_coverage=news_coverage,conditions=conditions,
                        decision_context=decision_context)
            if candidate_context is not None:
                kwargs.update(candidate_context=candidate_context,candidate_sink=candidates)
            report=self.cycles[key].tick(**kwargs)
            reports.append(report)
            if report["status"]=="catching_up":
                blocked.add(scope.instrument.instrument)
        comparison=None
        inventory_review=None
        if candidates:
            # Evaluate one batch at a common actual clock. Each candidate is
            # rechecked by Joe at that time. This batch contains only streams
            # with current changes during this tick, not an exhaustive scan.
            comparison=compare_entry_alternatives(candidates,as_of=utc(self.ledger.clock()),
                                                  provenance=self.ledger.provenance)
        if inventory_context is not None:
            # Use the current account-wide snapshot, not the manifest's
            # instruments. Unconfigured or unsupported holdings remain
            # explicit exceptions even when no candidate was generated.
            at=utc(self.ledger.clock())
            inventory=inventory_context(at)
            routes=[row["evaluation"] for row in comparison["candidates"]] if comparison else []
            inventory_review=review_inventory(inventory,routes,now=at)
            if comparison is not None:
                comparison["inventory_review"]=inventory_review
                selected=comparison["selected"]
                if selected is not None and (
                        not inventory_review["all_reviewed"]
                        or selected["position_review_id"]!=inventory_review["snapshot_id"]):
                    comparison["selected"]=None
                    comparison["status"]="independent_inventory_review_required"
                comparison.pop("comparison_id")
                comparison["comparison_id"]=_id(comparison)
        if comparison is not None:
            with self.ledger.db:
                self.ledger.db.execute("INSERT OR IGNORE INTO pattern_entry_batches VALUES(?,?,?)",
                    (comparison["comparison_id"],comparison["as_of"],_json(comparison)))
                for candidate in comparison["candidates"]:
                    link_pattern_decision(self.ledger.db,candidate["evaluation"],batch=comparison,candidate=candidate)
        if self.cycles and self.last_prune!=now.date():
            next(iter(self.cycles.values())).prune()
            with self.ledger.db:
                self.ledger.db.execute("PRAGMA secure_delete=ON")
                self.ledger.db.execute("DELETE FROM pattern_entry_batches WHERE evaluated_at<?",(_iso(boundary),))
            self.last_prune=now.date()
        feedback=pattern_feedback(self.ledger,since=now,through=utc(self.ledger.clock()),matured_only=True)
        return dict(component="pattern_learning",ben_feedback=feedback,status="observing" if reports else "no_active_verified_session",
                    streams=reports,configured=len(self.plans),
                    news_coverage="callback" if news_coverage else "unknown",
                    market_features="callback" if conditions else "quote_pattern_only",
                    **({"entry_comparison":comparison,"comparison_scope":"changed_streams_this_tick"}
                       if candidate_context is not None else {}),
                    **({"inventory_review":inventory_review} if inventory_context is not None else {}),
                    actual_fills=False,order_authorized=False,method_selected=False)
