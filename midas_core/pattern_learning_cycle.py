"""Connect the existing collector and Cronkite ledger to conditional Pi/Ben.

One bounded tick per explicitly verified instrument/session. No provider calls,
orders, scheduling changes or historical forecast creation. The collector
must supply append-only, uniquely keyed captures in receipt order.
"""
from collections import Counter
from midas_core.ben_learning import link_pattern_decision
from contextlib import closing
from dataclasses import replace
from datetime import datetime,timedelta
import json
from pathlib import Path
import sqlite3

from midas_core.trade_opportunity import VerifiedQuote,CostEstimate,FRESH,_id
from midas_core.trade_opportunity_bridge import (
    SnapshotScope,FEED,Ineligible,_normalize,_same_market_fields,
)
from midas_core.trade_pattern_research import Pattern,movement,MAX_PATTERN,MAX_CANDIDATES
from midas_core.pattern_profit_learning import PatternProfitLearning,ContextTrigger,ContextExit,ContextExitPattern,HoldingCandidate,MAX_PROFILES,_market,validate_continuation,adjacent_market
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
from midas_core.equity_learning_sessions import equity_windows
from midas_core.session_calendar import ET
from midas_core.market_archive import cutoff
from midas_core.pythagoras import utc
from midas_core.initial_decisions import decide_from_forecasts

VERSION="pattern-learning-cycle.v1"
MAX_BATCH=128
MAX_REEVALUATIONS_PER_QUOTE=64
MAX_QUANTITIES=8


def _instant(s):
    return utc(datetime.fromisoformat(s))


class PatternLearningCycle:
    """One stream's committed cursor and outcomes share the existing ledger.

    News is read through PatternProfitLearning from the existing ingested
    Cronkite journal. The optional trusted coverage callback supplies verified
    coverage, not headlines or guessed no-news states. It must be a bounded
    read-only function of (reference, interval_start, as_of) and return a
    coverage envelope or None. Conditions callback has the same signature
    and supplies a verified Conditions record or None. No callback may call
    a provider, write to this ledger or run a collector. Caller owns source
    verification and configured research authorization.
    """
    def __init__(self,ledger,source,scope,*,session_kind,start,exit_cutoff,
                 patterns,costs,max_gap,window_sessions,min_support,quantity_costs=(),continuation=None,next_market=None):
        if (not isinstance(ledger,ProspectiveLedger) or not isinstance(scope,SnapshotScope)
                or not isinstance(patterns,(list,tuple)) or not 1<=len(patterns)<=MAX_CANDIDATES
                or any(not isinstance(p,(Pattern,ContextTrigger,ContextExitPattern,HoldingCandidate)) for p in patterns) or len(set(patterns))!=len(patterns)
                or not isinstance(costs,CostEstimate)
                or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
                or type(window_sessions) is not int or not 1<=window_sessions<=90
                or type(min_support) is not int or not 1<=min_support<=10000):
            raise ValueError("Verified bounded learning-cycle configuration required")
        if (not isinstance(quantity_costs,(tuple,list))
                or len(quantity_costs)>=MAX_QUANTITIES
                or len(patterns)*(1+len(quantity_costs))>MAX_PROFILES
                or any(not isinstance(c,CostEstimate) for c in quantity_costs)
                or len({c.quantity for c in (costs,*quantity_costs)})!=1+len(quantity_costs)):
            raise ValueError("Distinct explicit quantity costs required")
        if scope.category=="US_OPTION" and any(isinstance(p,HoldingCandidate) for p in patterns):
            raise ValueError("Independent holding candidates require stock evidence")
        self.quantity_costs=(costs,*sorted(quantity_costs,key=lambda c:c.quantity))
        start,exit_cutoff=utc(start),utc(exit_cutoff)
        bounds=equity_windows(start.astimezone(ET).date(),scope.session_policy).get(session_kind)
        if (not bounds or (scope.category=="US_OPTION" and
                (session_kind!="regular" or scope.session_policy is not None or
                 scope.instrument.expiration!=start.astimezone(ET).date()))
                or not bounds[0]<=start<exit_cutoff<=bounds[1]
                or start<utc(scope.valid_from)):
            raise ValueError("Verified instrument session and cutoff required")
        self.ledger,self.db=ledger,ledger.db
        self.book=PatternProfitLearning(ledger)
        self.source=Path(source).resolve(strict=True)
        if any(name and Path(name).resolve()==self.source
               for _,_,name in self.db.execute("PRAGMA database_list")):
            raise ValueError("Source and learning databases must differ")
        self.scope,self.start,self.end,self.exit_cutoff=scope,start,bounds[1],exit_cutoff
        self.patterns,self.costs,self.max_gap=tuple(patterns),costs,max_gap
        self.window,self.minimum=window_sessions,min_support
        self.market=_json([scope.instrument.instrument,FEED,session_kind,_iso(bounds[0]),_iso(bounds[1])])
        self.continuation=None
        self.next_market=None
        if continuation is not None:
            if (scope.category not in ("US_STOCK","US_ETF") or session_kind!="regular"
                    or scope.session_policy is not None or exit_cutoff!=self.end
                    or not all(isinstance(p,HoldingCandidate) for p in patterns)):
                raise ValueError("Continuation requires regular stock holding-only plans")
            self.continuation=validate_continuation(continuation)
            if next_market is not None and next_market!=adjacent_market(self.market):
                raise ValueError("Continuation must use next exchange session")
            self.next_market=next_market
        elif next_market is not None:
            raise ValueError("Continuation policy required")
        self.stream=_id([VERSION,str(self.source),scope.category,scope.symbol,session_kind,_iso(bounds[0])])
        config=dict(version=VERSION,source=str(self.source),market=self.market,
                    scope_id=scope.verification_id,provider_id=scope.provider_instrument_id,
                    valid_from=_iso(scope.valid_from),verified_at=_iso(scope.verified_at),
                    size_unit=scope.size_unit,session_policy=scope.session_policy,
                    start=_iso(start),end=_iso(self.end),exit_cutoff=_iso(exit_cutoff),
                    patterns=[p.name for p in patterns],costs=costs.record(),
                    max_gap_seconds=max_gap.total_seconds(),window=window_sessions,minimum=min_support)
        if quantity_costs:
            config['quantity_costs']=[c.record() for c in self.quantity_costs[1:]]
        if self.continuation is not None:
            config.update(continuation=self.continuation,next_market=self.next_market)
        self.continuity_id=_id({k:config.get(k) for k in ("source","provider_id","size_unit",
                        "patterns","costs","quantity_costs","max_gap_seconds","window","minimum","continuation")})
        self.config=_json(config)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pattern_cycle_streams(
                id TEXT PRIMARY KEY, configuration TEXT NOT NULL,
                session_end TEXT NOT NULL, cursor TEXT NOT NULL, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pattern_cycle_dispositions(
                stream_id TEXT NOT NULL REFERENCES pattern_cycle_streams(id) ON DELETE CASCADE,
                received TEXT NOT NULL, evidence_id TEXT NOT NULL,
                disposition TEXT NOT NULL,payload TEXT NOT NULL,
                PRIMARY KEY(stream_id,received));
            CREATE INDEX IF NOT EXISTS pattern_cycle_received ON pattern_cycle_dispositions(received);
            CREATE TABLE IF NOT EXISTS pattern_cycle_reevaluations(
                stream_id TEXT NOT NULL REFERENCES pattern_cycle_streams(id) ON DELETE CASCADE,
                reference_id TEXT NOT NULL, signature TEXT NOT NULL,
                evaluated_at TEXT NOT NULL,payload TEXT NOT NULL,
                PRIMARY KEY(stream_id,reference_id,signature));
            CREATE INDEX IF NOT EXISTS pattern_reevaluation_time ON pattern_cycle_reevaluations(evaluated_at);
        """)
        with self.book.atomic_cycle():
            now=ledger._now()
            if utc(scope.verified_at)>now or start>now or start<_instant(cutoff(now)):
                raise ValueError("Scope not yet verified or outside authorized retention")
            self.db.execute("INSERT OR IGNORE INTO pattern_cycle_streams VALUES(?,?,?,?,?)",
                            (self.stream,self.config,_iso(self.end),_iso(start-timedelta(microseconds=1)),
                             _json(dict(history=[],last=None,ended=False))))
            saved=self.db.execute("SELECT configuration FROM pattern_cycle_streams WHERE id=?",
                                  (self.stream,)).fetchone()
            if saved!=(self.config,):
                raise ValueError("Stream policy changed; reconcile before continuing")

    def _rows(self,cursor,upper,limit):
        with closing(sqlite3.connect(self.source.as_uri()+"?mode=ro",uri=True,timeout=15)) as db:
            db.execute("PRAGMA query_only=ON")
            cols={r[1] for r in db.execute("PRAGMA table_info(captures)")}
            if not {"received","category","symbol","kind","status","payload"}<=cols:
                raise ValueError("Unsupported collector schema")
            index=[r[2] for r in db.execute("PRAGMA index_info(captures_market_cursor)")]
            if index[:4]!=["category","symbol","kind","received"]:
                raise ValueError("Missing bounded collector market cursor index")
            return db.execute("""SELECT received,status,payload FROM captures
                INDEXED BY captures_market_cursor
                WHERE category=? AND symbol=? AND kind='snapshot'
                  AND received>? AND received<=?
                ORDER BY received LIMIT ?""",
                (self.scope.category,self.scope.symbol,cursor,_iso(upper),limit+1)).fetchall()

    def _restore(self,record):
        return VerifiedQuote(self.scope.instrument,record["feed"],record["evidence_id"],
                             _instant(record["event_at"]),_instant(record["available_at"]),
                             record["bid"],record["ask"],record["bid_size"],record["ask_size"],
                             record["delay_minutes"],record["provenance"],record["session_kind"],
                             self.scope.session_policy)

    def _context(self,reference,start,news_coverage,conditions,*,as_of=None):
        now=self.ledger._now() if as_of is None else as_of
        news=news_coverage(reference,start,now) if news_coverage else None
        if news is not None:
            if not isinstance(news,dict):
                raise ValueError("Expected verified coverage envelope")
            # Canonical relevant versions come from the existing news ledger;
            # absent verified coverage never implies no news.
            news=dict(news)
            news.setdefault("event_ids",None)
        market=conditions(reference,start,now) if conditions else None
        return dict(news=news,conditions=market)

    def _exit_inputs(self,q,trigger,news_coverage,conditions,at):
        start=q.event_at-timedelta(seconds=trigger.lookback_seconds)
        return dict(as_of=at,**self._context(q,start,news_coverage,conditions,as_of=at))

    def _selected_exit(self,q,context,news_coverage,conditions):
        # Check a selected actual holding independently of any modeled
        # episode. The context adapter supplies verified inventory and rule
        # lineage; it cannot supply the exit assessment.
        if not isinstance(context,dict):
            return None
        position=context.get("position")
        rule=context.get("rule")
        if not isinstance(position,dict) or not position.get("quantity") or not isinstance(rule,dict):
            return None
        profile=rule.get("profile")
        if not isinstance(profile,dict) or "exit_trigger" not in profile:
            return None
        candidates=[p for p in self.patterns if p.name==profile.get("pattern")
                    and isinstance(p.exit,ContextExit)
                    and p.exit.record()==profile["exit_trigger"]]
        if len(candidates)!=1:
            return None
        now=self.ledger._now()
        if not q.available_at<=now<=q.event_at+FRESH:
            return None
        trigger=candidates[0].exit
        try:
            assessment=self.book.evaluate_context_exit(q,trigger,**self._exit_inputs(
                q,trigger,news_coverage,conditions,now))
        except (ValueError,TypeError,KeyError):
            return None
        return dict(assessment,pattern=candidates[0].name)

    def _record(self,capture,disposition,details):
        received,status,raw=capture
        evidence=_id([self.stream,received,status,raw])
        self.db.execute("INSERT INTO pattern_cycle_dispositions VALUES(?,?,?,?,?)",
                        (self.stream,received,evidence,disposition,_json(details)))

    def _invalidate(self,state,reason,evidence):
        state["history"]=[]
        return self.book.interrupt(self.market,reason=reason,evidence_id=evidence)

    def _forecast(self,q,state,open_ids,news_coverage,conditions,current_forecasts=None,trade_state=None,reevaluate=False):
        statuses=Counter()
        for ident in open_ids:
            if trade_state is not None and trade_state["quantity"]==0:
                continue
            if not q.available_at<=self.ledger._now()<=q.event_at+FRESH or self.ledger._now()>=self.exit_cutoff:
                statuses["stale_decision"]+=1
                break
            ep=self.book.report(ident)["episode"]
            if trade_state is not None and ep["costs"]["quantity"]!=trade_state["quantity"]:
                continue
            ctx=self._context(q,min(_instant(ep["entry"]["event_at"]),q.event_at-timedelta(microseconds=1)),news_coverage,conditions)
            now=self.ledger._now()
            if now>q.event_at+FRESH or now>=self.exit_cutoff:
                statuses["stale_decision"]+=1
                break
            try:
                result=self.book.hold(ident,q,trade_state=trade_state,**ctx)
            except ValueError as exc:
                if str(exc)!="Hold forecast requires latest fresh continuation" or (
                        self.ledger._now()<=q.event_at+FRESH and self.ledger._now()<self.exit_cutoff):
                    raise
                statuses["stale_decision"]+=1
                break
            statuses[result["status"]]+=1
            if current_forecasts is not None:
                current_forecasts.extend(result.get("forecasts",[]))
            if ctx["news"] is None:
                statuses["news_coverage_unknown"]+=1
        history=[self._restore(r) for r in state["history"]]
        moves="".join(movement(a,b) for a,b in zip(history,history[1:]))
        matched=False
        for pattern in self.patterns:
            contextual=isinstance(pattern,ContextTrigger)
            independent=isinstance(pattern,HoldingCandidate)
            if trade_state is not None and ((trade_state["quantity"]>0)!=independent):
                continue
            if not contextual and not moves.endswith(pattern.entry):
                continue
            matched=True
            if not q.available_at<=self.ledger._now()<=q.event_at+FRESH or self.ledger._now()>=self.exit_cutoff:
                statuses["stale_decision"]+=1
                break
            selected=[q] if contextual else history[-len(pattern.entry)-1:]
            start=q.event_at-timedelta(seconds=pattern.lookback_seconds) if contextual else min(selected[0].event_at,q.event_at-timedelta(microseconds=1))
            ctx=self._context(q,start,news_coverage,conditions)
            now=self.ledger._now()
            if now>q.event_at+FRESH or now>=self.exit_cutoff:
                statuses["stale_decision"]+=1
                break
            for costs in self.quantity_costs:
                if independent and trade_state is not None and costs.quantity!=trade_state["quantity"]:
                    continue
                try:
                    result=self.book.issue(selected,pattern,costs=costs,max_gap=self.max_gap,
                                           exit_cutoff=self.exit_cutoff,window_sessions=self.window,
                                           min_support=self.minimum,trade_state=trade_state,reevaluate=reevaluate,
                                           quantity_alternative=costs!=self.costs,continuation=self.continuation,**ctx)
                except ValueError as exc:
                    if str(exc)!="Cannot issue stale or retrospective entry":
                        raise
                    statuses["stale_decision"]+=1
                    break
                statuses[result["status"]]+=1
                if current_forecasts is not None:
                    current_forecasts.extend(result.get("forecasts",[]))
                if ctx["news"] is None:
                    statuses["news_coverage_unknown"]+=1
        if not matched:
            statuses["no_entry_pattern"]+=1
        return dict(statuses)

    def _evidence_signature(self,q,state,ctx,news_coverage,conditions,at):
        """Hash meaningful evidence, not refresh timestamps or receipt IDs.

        Use the union of relevant intervals on the unchanged reference.
        The actual per-candidate contexts are checked again when forecasting.
        Unknown is distinct from verified absence. Account snapshots are
        revalidated each review, but a new timestamp alone is not a trigger.
        """
        starts=[q.event_at-timedelta(microseconds=1)]
        starts.extend(_instant(r["event_at"]) for r in state["history"])
        for p in self.patterns:
            if isinstance(p,ContextTrigger):
                starts.append(q.event_at-timedelta(seconds=p.lookback_seconds))
            if isinstance(p.exit,ContextExit):
                starts.append(q.event_at-timedelta(seconds=p.exit.lookback_seconds))
        for (encoded,) in self.db.execute(
                "SELECT payload FROM pattern_episodes WHERE market=? AND status='open'",(self.market,)):
            starts.append(_instant(json.loads(encoded)["entry"]["event_at"]))
        # Bound by the actual candidate/episode windows; a correction or new
        # relevant version after the quote can change this signature.
        start=min(starts)
        context=self._context(q,start,news_coverage,conditions,as_of=at)
        news=self.book._news(context["news"],q,start,at)
        feature=context["conditions"]
        market=None if feature is None else feature.record(q,at)
        material=dict(reference=q.evidence_id,
                      news=None if news is None else dict(scope=news["scope"],event_ids=news["event_ids"]),
                      features=None if market is None else dict(version=market["version"],labels=market["labels"]))
        if isinstance(ctx,dict):
            pos=ctx.get("position")
            rule=ctx.get("rule")
            history=ctx.get("trade_state")
            audit=ctx.get("context_evidence")
            material["decision_context"]=dict(
                trade_type=ctx.get("trade_type"),entry_budget=ctx.get("entry_budget"),
                overnight=ctx.get("overnight_authorization_id"),
                position={k:pos.get(k) for k in ("instrument","quantity","available_quantity","coverage_verified","hold_profile")}
                         if isinstance(pos,dict) else None,
                rule={k:rule.get(k) for k in ("rule_id","profile","evidence_id")} if isinstance(rule,dict) else None,
                trade_state_required="trade_state" in ctx,
                trade_state=dict(profile=history.get("profile"),quantity=history.get("quantity"),
                                 last_fill=history.get("last_fill"),
                                 consumed_prediction_ids=history.get("consumed_prediction_ids"),
                                 prior_realized_net=history.get("prior_realized_net"),
                                 remaining_lots=history.get("remaining_lots"),
                                 remaining_gross_basis=history.get("remaining_gross_basis"),
                                 last_sale=history.get("last_sale"))
                            if isinstance(history,dict) else None,
                audit={k:audit.get(k) for k in ("status","budget_status","trade_state_status",
                       "available_funds","daily_realized_pnl","committed","risk_screen_approved","risk_screen_reason")}
                      if isinstance(audit,dict) else None)
        else:
            material["decision_context"]=None
        material["cutoff_reached"]=at>=self.exit_cutoff
        return _id(material)

    def _remember_signature(self,state,q,signature):
        if state.get("reevaluation_reference")!=q.evidence_id:
            state["reevaluation_reference"]=q.evidence_id
            state["reevaluation_signatures"]=[]
        keys=state["reevaluation_signatures"]
        if signature in keys or len(keys)>=MAX_REEVALUATIONS_PER_QUOTE:
            return False
        keys.append(signature)
        return True

    def _review_contexts(self,q,now,decision_context,candidate_context):
        if candidate_context is None:
            return [(self.costs,decision_context(q,now) if decision_context else None)]
        contexts=[(c,candidate_context(q,now,c)) for c in self.quantity_costs]
        # All alternatives must describe the same independently reconciled
        # current inventory and actual prior action. Profile evidence and
        # Warren's size-specific budget may differ; account state may not.
        def inventory(ctx):
            if not isinstance(ctx,dict):
                return None
            pos=ctx.get("position")
            if not isinstance(pos,dict) or type(pos.get("quantity")) is not int or pos["quantity"]<0:
                return None
            return dict(trade_type=ctx.get("trade_type"),position={k:pos.get(k) for k in
                        ("instrument","quantity","available_quantity","review_id","coverage_verified","provenance")},
                        trade_state=ctx.get("trade_state"),trade_state_required="trade_state" in ctx)
        first=inventory(contexts[0][1])
        if any(inventory(ctx)!=first for _,ctx in contexts[1:]):
            # Unknown rather than assuming flat or evaluating a partial
            # account snapshot. Retain one explicit review in the batch.
            return [(self.costs,None)]
        if first is not None and first["position"]["quantity"]>0:
            # Only the actual holding quantity may be reviewed. A size
            # alternative is not permission to increase or partially exit.
            matched=[(c,ctx) for c,ctx in contexts if c.quantity==first["position"]["quantity"]]
            return matched or contexts[:1]
        return contexts

    def _review_signature(self,q,state,contexts,news_coverage,conditions,at):
        if len(self.quantity_costs)==1:
            return self._evidence_signature(q,state,contexts[0][1],news_coverage,conditions,at)
        return _id([[c.record(),self._evidence_signature(q,state,ctx,news_coverage,conditions,at)]
                    for c,ctx in contexts])

    def _route_contexts(self,q,contexts,current,news_coverage,conditions,*,candidate_sink=None):
        routes=[]
        for costs,ctx in contexts:
            forecasts=[f for f in current if f["profile"]["costs"]==costs.record()]
            decision_cutoff=self.exit_cutoff
            profile=ctx.get("rule",{}).get("profile") if isinstance(ctx,dict) and isinstance(ctx.get("rule"),dict) else None
            pos=ctx.get("position") if isinstance(ctx,dict) else None
            # Only independently verified existing overnight permission
            # permits a multi-session HOLD review. Missing permission keeps
            # the original mandatory session cutoff.
            if (self.continuation is not None and isinstance(profile,dict)
                    and isinstance(pos,dict) and type(pos.get("quantity")) is int and pos["quantity"]>0
                    and profile.get("holding_scope")=="multi_session"
                    and profile.get("continuation_scope")==self.continuation["scope"]
                    and profile.get("carry_per_session")==self.continuation["carry_per_session"]
                    and profile.get("max_sessions")==self.continuation["max_sessions"]
                    and isinstance(ctx.get("overnight_authorization_id"),str)
                    and ctx["overnight_authorization_id"].strip()):
                decision_cutoff=None
            args=dict(reference=q,forecasts=forecasts,context=ctx,costs=costs,
                      scope_id=self.scope.verification_id,max_gap=self.max_gap,
                      exit_cutoff=decision_cutoff,
                      contextual_exit=self._selected_exit(q,ctx,news_coverage,conditions))
            d=decide_from_forecasts(q,forecasts,as_of=self.ledger._now(),
                        provenance=self.ledger.provenance,scope_id=args["scope_id"],
                        costs=costs,max_gap=self.max_gap,exit_cutoff=decision_cutoff,
                        context=ctx,contextual_exit=args["contextual_exit"])
            if candidate_sink is not None:
                candidate_sink.append(args)
                d["candidate_only"]=True
            else:
                link_pattern_decision(self.db,d)
            routes.append(d)
        return routes

    def _reevaluate(self,q,state,result,news_coverage,conditions,decision_context,
                    candidate_context=None,candidate_sink=None):
        at=self.ledger._now()
        if not q.available_at<=at<=q.event_at+FRESH or at>=self.end:
            return
        contexts=self._review_contexts(q,at,decision_context,candidate_context)
        ctx=contexts[0][1]
        signature=self._review_signature(q,state,contexts,news_coverage,conditions,at)

        if not self._remember_signature(state,q,signature):
            return
        # Do not feed the same price event to observe() a second time.
        outcomes=self.book.reevaluate_context_exits(q,exit_context=lambda ref,trigger:
                          self._exit_inputs(ref,trigger,news_coverage,conditions,at))
        current=[]
        statuses={}
        trade_state=ctx.get("trade_state") if isinstance(ctx,dict) else None
        if self.ledger._now()<self.exit_cutoff:
            open_ids=[r[0] for r in self.db.execute(
                "SELECT id FROM pattern_episodes WHERE market=? AND status='open' ORDER BY id",(self.market,))]
            statuses=self._forecast(q,state,open_ids,news_coverage,conditions,current,
                                    trade_state=trade_state,reevaluate=True)
        # Old immutable checkpoints may be returned by the learner, but
        # they are not new evidence or new decisions on the changed state.
        current=[f for f in current if _instant(f["recorded_at"])>=at
                 and f["reference"]==q.record()]
        details=dict(reference=q.record(),signature=signature,forecasts=statuses,
                     outcomes=outcomes,actual_fills=False,order_authorized=False)
        if decision_context is not None or candidate_context is not None:
            routes=self._route_contexts(q,contexts,current,news_coverage,conditions,
                                        candidate_sink=candidate_sink)
            if candidate_context is None:
                details["decision"]=routes[0]
                result["decisions"].extend(routes)
            else:
                details["candidate_reviews"]=routes
                result["candidate_reviews"].extend(routes)
        self.db.execute("INSERT INTO pattern_cycle_reevaluations VALUES(?,?,?,?,?)",
                        (self.stream,q.evidence_id,signature,_iso(at),_json(details)))
        result.setdefault("reevaluations",[]).append(details)
        for key,n in statuses.items():
            result["forecast_statuses"][key]=result["forecast_statuses"].get(key,0)+n

    def tick(self,*,limit=MAX_BATCH,news_coverage=None,conditions=None,decision_context=None,
             candidate_context=None,candidate_sink=None):
        """Grade all new eligible observations; issue only at a fresh tail.

        Catch-up is evidence processing, never a reconstructed prediction.
        Raw capture dispositions, history, forecasts and grades commit together
        or roll back together. The tail is the latest row known to this read,
        not proof of complete upstream coverage.
        """
        if type(limit) is not int or not 1<=limit<=MAX_BATCH:
            raise ValueError("Bounded tick limit required")
        if (any(x is not None and not callable(x) for x in (news_coverage,conditions,decision_context,candidate_context))
                or (candidate_context is not None and (decision_context is not None or not isinstance(candidate_sink,list)))
                or (candidate_context is None and candidate_sink is not None)
                or (len(self.quantity_costs)>1 and decision_context is not None)):
            raise ValueError("Expected verified context callbacks")
        with self.book.atomic_cycle():
            now=self.ledger._now()
            cursor,encoded=self.db.execute("SELECT cursor,state FROM pattern_cycle_streams WHERE id=?",
                                           (self.stream,)).fetchone()
            state=json.loads(encoded)
            result=dict(stream_id=self.stream,processed=0,dispositions={},forecast_statuses={},
                        order_authorized=False,actual_fills=False,method_selected=False)
            if decision_context is not None:
                result["decisions"]=[]
            if candidate_context is not None:
                result["candidate_reviews"]=[]
            if state["ended"]:
                return dict(result,status="session_ended")
            upper=min(now,self.end)
            rows=self._rows(cursor,upper,limit)
            if any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
                raise ValueError("Collector receipt keys not unique and ordered")
            more=len(rows)>limit
            counts=Counter()
            reviewed_tail=False
            for index,capture in enumerate(rows[:limit]):
                received,status,raw=capture
                evidence=_id([self.stream,received,status,raw])
                details=dict(forecasts={},outcomes=[])
                try:
                    q=_normalize(self.scope,received,status,raw,upper)
                    if self.ledger.provenance=="synthetic":
                        q=replace(q,provenance="synthetic",session_policy=self.scope.session_policy)
                except Ineligible as exc:
                    disposition=str(exc)
                    details["unresolved"]=self._invalidate(state,"ineligible_capture",evidence)
                else:
                    previous=self._restore(state["last"]) if state["last"] else None
                    if _market(q)!=self.market:
                        disposition="unverified_session_capture"
                        details["unresolved"]=self._invalidate(state,disposition,evidence)
                    elif previous and q.event_at==previous.event_at:
                        if _same_market_fields(previous)==_same_market_fields(q):
                            disposition="repeated_quote_event"
                        else:
                            disposition="conflicting_capture"
                            details["unresolved"]=self._invalidate(state,disposition,evidence)
                    elif previous and (q.event_at<previous.event_at or q.available_at<=previous.available_at):
                        disposition="out_of_order_capture"
                        details["unresolved"]=self._invalidate(state,disposition,evidence)
                    else:
                        if previous and (q.event_at-previous.event_at>self.max_gap or q.event_at<=previous.available_at):
                            state["history"]=[]
                        state["last"]=q.record()
                        state["history"]=(state["history"]+[q.record()])[-(MAX_PATTERN+1):]
                        details["quote_evidence_id"]=q.evidence_id
                        at=self.ledger._now()
                        fresh_tail=(not more and index==len(rows)-1 and
                                    q.available_at<=at<=q.event_at+FRESH)
                        # Only the fresh tail may use the current clock.
                        # Catch-up exit outcomes require receipt-time context.
                        resumed=[]
                        if previous is None and self.continuation is not None:
                            resumed=self.book.resume_stock_session(q,continuation=self.continuation,evidence_id=evidence,
                                continuity_id=self.continuity_id,exit_context=lambda ref,trigger:
                                self._exit_inputs(ref,trigger,news_coverage,conditions,at if fresh_tail else ref.available_at))
                        details["outcomes"]=resumed+self.book.observe(q,exit_context=lambda ref,trigger:
                            self._exit_inputs(ref,trigger,news_coverage,conditions,
                                              at if fresh_tail else ref.available_at))
                        disposition="eligible_quote"
                        current_forecasts=[]
                        contexts=self._review_contexts(q,self.ledger._now(),decision_context,candidate_context) if fresh_tail else [(self.costs,None)]
                        ctx=contexts[0][1]
                        trade_state=ctx.get("trade_state") if isinstance(ctx,dict) else None
                        if fresh_tail:
                            reviewed_tail=True
                            if any(x is not None for x in (news_coverage,conditions,decision_context,candidate_context)):
                                signature=self._review_signature(q,state,contexts,news_coverage,conditions,at)
                                self._remember_signature(state,q,signature)
                        if fresh_tail and self.ledger._now()<self.exit_cutoff:
                            open_ids=[o["episode_id"] for o in details["outcomes"] if o["status"]=="open"]
                            details["forecasts"]=self._forecast(q,state,open_ids,news_coverage,conditions,
                                                              current_forecasts,trade_state=trade_state)
                        else:
                            details["forecasts"]={"grading_only_no_retroactive_forecast":1}
                        if fresh_tail and (decision_context is not None or candidate_context is not None):
                            routes=self._route_contexts(q,contexts,current_forecasts,news_coverage,conditions,
                                                        candidate_sink=candidate_sink)
                            if candidate_context is None:
                                details["decision"]=routes[0]
                                result["decisions"].extend(routes)
                            else:
                                details["candidate_reviews"]=routes
                                result["candidate_reviews"].extend(routes)
                self._record(capture,disposition,details)
                counts[disposition]+=1
                for key,n in details["forecasts"].items():
                    result["forecast_statuses"][key]=result["forecast_statuses"].get(key,0)+n
                cursor=received
                result["processed"]+=1
            if (not more and not reviewed_tail and state["history"] and state["last"]
                    and any(x is not None for x in (news_coverage,conditions,decision_context,candidate_context))):
                q=self._restore(state["last"])
                self._reevaluate(q,state,result,news_coverage,conditions,decision_context,candidate_context,candidate_sink)
            if not more and upper==self.end:
                end_id=_id([self.stream,"session_end",_iso(self.end)])
                if self.continuation is not None and state["last"]:
                    outcome=self.book.close_stock_session(self.market,continuation=self.continuation,
                                                          next_market=self.next_market,evidence_id=end_id,
                                                          continuity_id=self.continuity_id)
                    result["carried_at_end"]=outcome["carried"]
                    result["unresolved_at_end"]=outcome["unresolved"]
                else:
                    result["unresolved_at_end"]=self._invalidate(state,"session_ended_without_verified_exit",end_id)
                state["ended"]=True
            self.db.execute("UPDATE pattern_cycle_streams SET cursor=?,state=? WHERE id=?",
                            (cursor,_json(state),self.stream))
            return dict(result,status="catching_up" if more else ("session_ended" if state["ended"] else "observing"),
                        dispositions=dict(counts),cursor=cursor)

    def prune(self):
        """Prune only this learning cycle's records using approved retention."""
        with self.book.atomic_cycle():
            now=self.ledger._now()
            boundary=_iso(_instant(cutoff(now)))
            self.db.execute("PRAGMA secure_delete=ON")
            dispositions=self.db.execute("DELETE FROM pattern_cycle_dispositions WHERE received<?",(boundary,)).rowcount
            reevaluations=self.db.execute("DELETE FROM pattern_cycle_reevaluations WHERE evaluated_at<?",(boundary,)).rowcount
            streams=self.db.execute("DELETE FROM pattern_cycle_streams WHERE session_end<?",(boundary,)).rowcount
            # An intraday stream can straddle the rolling retention boundary.
            for ident,encoded in self.db.execute("""SELECT id,state FROM pattern_cycle_streams
                WHERE json_extract(configuration,'$.start')<?""",(boundary,)).fetchall():
                state=json.loads(encoded)
                state["history"]=[q for q in state["history"] if q["event_at"]>=boundary]
                if state["last"] and state["last"]["event_at"]<boundary:
                    state["last"]=None
                self.db.execute("UPDATE pattern_cycle_streams SET state=? WHERE id=?",(_json(state),ident))
            return dict(dispositions=dispositions,reevaluations=reevaluations,streams=streams,episodes=self.book.prune())
