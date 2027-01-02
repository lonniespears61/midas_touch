"""Durable conditional entry/exit profit learning in the existing Pi/Ben ledger.

Variable-duration prospective quote experiments, not simulated broker orders.
One open episode per exact market and pattern; one hold sample per episode
and conditional profile. All input scopes/feature derivations are independently
verified by the caller. Unknown news coverage is not a no-event observation.
"""
from midas_core.ben_learning import init_pattern_feedback
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal
import json
from types import SimpleNamespace

from midas_core.trade_opportunity import VerifiedQuote,CostEstimate,FRESH,_id
from midas_core.trade_pattern_research import Pattern,movement,MAX_PATTERN
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
from midas_core.probability_learning import outcome_contribution
from midas_core.market_learning_bridge import current_session
from midas_core.market_archive import cutoff
from midas_core.pythagoras import utc
from midas_core.confirmed_trade_state import state_profile
from midas_core.session_calendar import ET,session_hours

VERSION="conditional-pattern-profit.v1"
MAX_PROFILES=64
MAX_HISTORY=MAX_PATTERN+1
MAX_SAMPLES=10000
LABELS=("profit","loss","flat")


def _label(x):
    return isinstance(x,str) and 0<len(x.strip())<=128


def validate_continuation(value):
    if (not isinstance(value,dict) or set(value)!={"scope","carry_per_session","max_sessions"}
            or not _label(value["scope"]) or type(value["max_sessions"]) is not int
            or not 2<=value["max_sessions"]<=16):
        raise ValueError("Explicit bounded stock continuation required")
    carry=Decimal(str(value["carry_per_session"]))
    if not carry.is_finite() or carry<0:
        raise ValueError("Explicit nonnegative overnight carry cost required")
    return dict(value,carry_per_session=str(carry))


def adjacent_market(market):
    instrument,feed,kind,opened,closed=json.loads(market)
    day=_instant(opened).astimezone(ET).date()
    bounds=session_hours(day)
    if (not instrument.startswith("equity:") or kind!="regular" or
            not bounds or tuple(map(utc,bounds))!=(_instant(opened),_instant(closed))):
        raise ValueError("Expected exact regular stock session")
    following=day+timedelta(days=1)
    while session_hours(following) is None:
        following+=timedelta(days=1)
    return _json([instrument,feed,kind,*map(_iso,session_hours(following))])


def _market(q):
    return _json([q.contract.instrument,q.feed,q.session_kind,
                  _iso(q.session_start),_iso(q.session_end)])


def _instant(x):
    return utc(datetime.fromisoformat(x))


def _prices(record):
    return SimpleNamespace(bid=Decimal(record["bid"]),ask=Decimal(record["ask"]))


def _net(episode, bid):
    if episode.get("holding_basis")=="sell_now":
        # Both alternatives liquidate the same quantity; common closing
        # expenses cancel. Deduct explicitly declared incremental costs.
        return ((Decimal(bid)-Decimal(episode["entry"]["bid"]))*episode["factor"]
                -Decimal(episode["incremental_cost"])
                -Decimal(episode.get("carry_per_session","0"))*episode.get("sessions_elapsed",0))
    return (Decimal(bid)-Decimal(episode["entry"]["ask"]))*episode["factor"]-Decimal(episode["costs"]["estimated_total"])


def _distribution(values):
    counts=[0,0,0]
    total=Decimal(0)
    for value in values:
        direction,_=outcome_contribution(value)
        counts[direction]+=1
        total+=Decimal(value)
    n=len(values)
    return dict(counts=dict(zip(LABELS,counts)),
                probabilities={label:str(Decimal(c)/n) if n else None
                               for label,c in zip(LABELS,counts)},
                expected_net=str(total/n) if n else None)


def canonical_news_observations(db,reference,start,through,as_of,*,require_ingested=False):
    """Shared relevant, canonical point-in-time Cronkite cohort.

    An adapter requiring recorded-journal completeness must not silently
    exclude a relevant row whose actual ingestion was after its decision.
    """
    instrument=getattr(reference.contract,"underlying",reference.contract.provider_id)
    return canonical_news_for_instrument(db,instrument,start,through,as_of,
                                         require_ingested=require_ingested)


def canonical_news_for_instrument(db,instrument,start,through,as_of,*,require_ingested=False):
    """Shared canonical news selection for an independently resolved symbol.

    Historical bar research must not fabricate a VerifiedQuote to use this.
    Caller owns exact dated instrument identity and coverage verification.
    """
    if not isinstance(instrument,str) or not instrument.strip():
        raise ValueError("Exact news instrument required")
    rows=db.execute("""SELECT id,version,payload,ingested_at,story,seen_at FROM news_observations
        WHERE seen_at>? AND seen_at<=? ORDER BY id LIMIT ?""",
        (_iso(start),_iso(through),MAX_SAMPLES+1)).fetchall()
    if len(rows)>MAX_SAMPLES:
        raise ValueError("Unbounded news context")
    versions={}
    for ident,version,encoded,ingested,story,seen in rows:
        item=json.loads(encoded)
        if (item.get("source")!="manual" and item.get("clock_consistent") is True
                and item.get("relevance_status")=="candidate" and item.get("freshness")=="fresh"
                and (instrument in item.get("affected_symbols",[]) or
                     instrument=="SPY" and instrument in item.get("scope",[]))):
            if _instant(ingested)>as_of:
                if require_ingested:
                    raise ValueError("Relevant news not ingested at the decision clock")
                continue
            versions.setdefault(version,dict(id=ident,version=version,payload=item,
                                             ingested_at=ingested,story=story,seen_at=seen))
    return list(versions.values())


@dataclass(frozen=True)
class Conditions:
    """Verified point-in-time market feature state, not unverified weights.

    The adapter owns verification of feature meaning and completeness, e.g.
    a frozen magnitude/volume/spread classification. Evidence IDs establish
    lineage; only version and categorical labels define the learning profile.
    """
    version:str
    labels:tuple
    evidence_ids:tuple
    reference_id:str
    available_at:datetime

    def record(self,reference,now):
        if (not _label(self.version) or self.reference_id!=reference.evidence_id
                or not isinstance(self.labels,tuple) or not 1<=len(self.labels)<=16
                or any(not isinstance(x,tuple) or len(x)!=2 or not all(_label(v) for v in x)
                       for x in self.labels)
                or len({k for k,v in self.labels})!=len(self.labels)
                or not isinstance(self.evidence_ids,tuple) or not 1<=len(self.evidence_ids)<=256
                or any(not _label(x) for x in self.evidence_ids)
                or len(set(self.evidence_ids))!=len(self.evidence_ids)
                or not reference.available_at<=utc(self.available_at)<=now):
            raise ValueError("Incomplete or future market context")
        return dict(version=self.version,labels=dict(self.labels),evidence_ids=list(self.evidence_ids),
                    reference_id=self.reference_id,available_at=_iso(self.available_at))



@dataclass(frozen=True)
class ContextExit:
    """Independently verified contextual terminal condition, not a price gate."""
    feature_version:str
    labels:tuple
    lookback_seconds:int

    def __post_init__(self):
        if (not _label(self.feature_version)
                or not isinstance(self.labels,tuple) or not 1<=len(self.labels)<=16
                or any(not isinstance(p,tuple) or len(p)!=2
                       or not all(_label(v) for v in p)
                       or v_is_unknown(p[1]) for p in self.labels)
                or len({k for k,v in self.labels})!=len(self.labels)
                or not {"news","rumor"}&{k for k,v in self.labels}
                or type(self.lookback_seconds) is not int
                or not 1<=self.lookback_seconds<=86400):
            raise ValueError("Explicit contextual exit and bounded lookback required")
        object.__setattr__(self,"labels",tuple(sorted(self.labels)))

    def record(self):
        return dict(feature_version=self.feature_version,labels=dict(self.labels),
                    lookback_seconds=self.lookback_seconds)


def v_is_unknown(value):
    return value in ("unknown","covered_no_event","none")


@dataclass(frozen=True)
class ContextExitPattern:
    """Observed price entry with an independently contextual exit."""
    entry:str
    exit:ContextExit

    def __post_init__(self):
        if not isinstance(self.exit,ContextExit):
            raise ValueError("Explicit contextual exit required")
        Pattern(self.entry,"U")

    @property
    def name(self):
        return self.entry+"/context:"+_id(self.exit.record())


@dataclass(frozen=True)
class ContextTrigger:
    """A declared research candidate with a contextual entry, not a price gate.

    The trusted Conditions adapter classifies a known relevant news/rumor
    event. Canonical relevant Cronkite versions must independently exist.
    The exit sequence is the candidate's predeclared outcome rule, not a
    mandatory price confirmation at entry or an order instruction.
    """
    feature_version:str
    labels:tuple
    lookback_seconds:int
    exit:str|ContextExit

    def __post_init__(self):
        if (not _label(self.feature_version)
                or not isinstance(self.labels,tuple) or not 1<=len(self.labels)<=16
                or any(not isinstance(p,tuple) or len(p)!=2
                       or not all(_label(v) for v in p)
                       or p[1] in ("unknown","covered_no_event","none")
                       for p in self.labels)
                or len({k for k,v in self.labels})!=len(self.labels)
                or not {"news","rumor"}&{k for k,v in self.labels}
                or type(self.lookback_seconds) is not int
                or not 1<=self.lookback_seconds<=86400):
            raise ValueError("Explicit news or rumor trigger and bounded lookback required")
        if not isinstance(self.exit,ContextExit):
            Pattern("U",self.exit)  # validate only the proposed exit sequence
        object.__setattr__(self,"labels",tuple(sorted(self.labels)))

    def record(self):
        return dict(feature_version=self.feature_version,labels=dict(self.labels),
                    lookback_seconds=self.lookback_seconds,
                    exit=self.exit.record() if isinstance(self.exit,ContextExit) else self.exit)

    @property
    def name(self):
        return "context:"+_id(self.record())+"/"+("context" if isinstance(self.exit,ContextExit) else self.exit)


@dataclass(frozen=True)
class HoldingCandidate:
    """Standalone same-session hold comparison, not a hypothetical purchase.

    entry is an optional *current* movement condition, not purchase lineage.
    incremental_cost is the modeled difference in costs between holding
    until the declared exit and selling now, for the exact candidate size.
    """
    entry:str
    exit:str|ContextExit
    incremental_cost:str

    def __post_init__(self):
        if not isinstance(self.entry,str):
            raise ValueError("Explicit holding observation condition required")
        Pattern(self.entry or "U","U" if isinstance(self.exit,ContextExit) else self.exit)
        cost=Decimal(str(self.incremental_cost))
        if not cost.is_finite() or cost<0:
            raise ValueError("Explicit nonnegative incremental holding cost required")
        object.__setattr__(self,"incremental_cost",str(cost))

    @property
    def name(self):
        terminal=self.exit.record() if isinstance(self.exit,ContextExit) else self.exit
        return "hold:"+_id([self.entry,terminal,self.incremental_cost])


class PatternProfitLearning:
    """Use the current learning database and monotonic clock, not a new archive.

    Each pattern forecast is frozen before subsequent observations. The
    ordered authorized quote consumer must deliver all eligible observations
    or explicitly resolve a gap; this class cannot authenticate completeness.
    No historical forecast backfill, candidate ranking or strategy promotion.
    """
    def __init__(self,ledger):
        if not isinstance(ledger,ProspectiveLedger):
            raise ValueError("Existing prospective ledger required")
        self.ledger,self.db=ledger,ledger.db
        self._in_cycle=False
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pattern_episodes(
                id TEXT PRIMARY KEY, market TEXT NOT NULL, pattern TEXT NOT NULL,
                session INTEGER NOT NULL, recorded_at TEXT NOT NULL,
                status TEXT NOT NULL,payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS pattern_active
                ON pattern_episodes(market,pattern,status);
            CREATE INDEX IF NOT EXISTS pattern_retention ON pattern_episodes(recorded_at);
            CREATE TABLE IF NOT EXISTS pattern_forecasts(
                id TEXT PRIMARY KEY,episode_id TEXT NOT NULL REFERENCES pattern_episodes(id) ON DELETE CASCADE,
                profile TEXT NOT NULL,session INTEGER NOT NULL,recorded_at TEXT NOT NULL,
                payload TEXT NOT NULL,UNIQUE(episode_id,profile));
            CREATE INDEX IF NOT EXISTS pattern_profile ON pattern_forecasts(profile,session,recorded_at);
            CREATE TABLE IF NOT EXISTS pattern_grades(
                forecast_id TEXT PRIMARY KEY REFERENCES pattern_forecasts(id) ON DELETE CASCADE,
                evaluated_at TEXT NOT NULL,payload TEXT NOT NULL);
        """)

        init_pattern_feedback(self.db)

    @contextmanager
    def _transaction(self):
        if self._in_cycle:
            if not self.db.in_transaction:
                raise RuntimeError("Cycle transaction missing")
            yield
        else:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                yield

    @contextmanager
    def atomic_cycle(self):
        """Commit the consumer cursor, forecasts and grades together.

        A single caller owns this instance; no nested cycle or unrelated
        transaction is allowed. A failure rolls back the whole batch.
        """
        if self._in_cycle or self.db.in_transaction:
            raise RuntimeError("Unexpected active learning transaction")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._in_cycle=True
            try:
                yield
            finally:
                self._in_cycle=False

    def _quote(self,q):
        if not isinstance(q,VerifiedQuote) or q.provenance!=self.ledger.provenance:
            raise ValueError("Verified quote must match ledger provenance")

    def _news(self,context,reference,start,now):
        # Same existing Cronkite ingested evidence semantics as matched news
        # experiment; coverage itself is established by the external verifier.
        if context is None:
            return None
        if not isinstance(context,dict) or not all(k in context for k in
                ("scope","coverage_id","start","through","available_at","event_ids")):
            raise ValueError("Incomplete verified news coverage")
        if not _label(context["scope"]) or not _label(context["coverage_id"]):
            raise ValueError("News coverage identity required")
        begin,through,available=map(utc,(context["start"],context["through"],context["available_at"]))
        ids=context["event_ids"]
        if (not begin<=start<reference.event_at<=through<=available<=now
                or (ids is not None and (not isinstance(ids,(list,tuple)) or len(ids)>256
                    or any(type(x) is not int or x<1 for x in ids) or len(set(ids))!=len(ids)))):
            raise ValueError("News coverage incomplete or not yet available")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_observations'").fetchone():
            raise ValueError("No ingested Cronkite evidence")
        canonical=canonical_news_observations(self.db,reference,start,through,available)
        versions={row["version"]:row["id"] for row in canonical}
        # A trusted coverage adapter may request canonical IDs directly
        # from the existing ingested journal. None is not unknown coverage:
        # the explicit scope, interval and availability checks above apply.
        if ids is None:
            ids=sorted(versions.values())
        if len(ids)>256 or sorted(ids)!=sorted(versions.values()):
            raise ValueError("News context omits or misidentifies known relevant versions")
        return dict(scope=context["scope"],coverage_id=context["coverage_id"],
                    start=_iso(begin),through=_iso(through),available_at=_iso(available),
                    event_ids=sorted(ids),state="event" if ids else "covered_no_event")

    def _context(self,reference,start,conditions,news,now):
        if conditions is not None and not isinstance(conditions,Conditions):
            raise ValueError("Verified Conditions required")
        market=conditions.record(reference,now) if conditions else dict(version="quote-pattern-only.v1",labels={})
        return dict(market=market,news=self._news(news,reference,start,now))

    def _estimate(self,profile,session,window,minimum,now):
        rows=self.db.execute("""SELECT f.episode_id,g.payload FROM pattern_forecasts f
            LEFT JOIN pattern_grades g ON g.forecast_id=f.id AND g.evaluated_at<=?
            WHERE f.profile=? AND f.session BETWEEN ? AND ? AND f.recorded_at<=?
            ORDER BY f.recorded_at,f.id LIMIT ?""",
            (_iso(now),profile,session-window+1,session,_iso(now),MAX_SAMPLES+1)).fetchall()
        if len(rows)>MAX_SAMPLES:
            return dict(status="bounded_support_exceeded",probabilities=None,expected_net=None,
                        hold_comparison=None)
        nets=[]; increments=[]; durations=[]; unknown=0; pending=0
        for _,encoded in rows:
            if encoded is None:
                pending+=1
                continue
            grade=json.loads(encoded)
            if grade["status"]!="resolved":
                unknown+=1
                continue
            nets.append(grade["net"])
            # Duration must come from every resolved outcome in this cohort.
            seconds=grade.get("holding_seconds")
            if type(seconds) in (int,float) and 0<seconds< float("inf"):
                durations.append(Decimal(str(seconds)))
            if grade["incremental_net"] is not None:
                increments.append(grade["incremental_net"])
        result=dict(status="exploratory" if len(nets)>=minimum and not unknown else
                    ("unresolved_evidence" if unknown else "insufficient_evidence"),
                    resolved=len(nets),unresolved=unknown,pending=pending,
                    probabilities=None,expected_net=None,hold_comparison=None,
                    closed_only=_distribution(nets))
        # Pending outcomes have not matured; unknown terminal paths cannot
        # silently vanish from the empirical probability/expectancy estimate.
        if result["status"]=="exploratory":
            stats=_distribution(nets)
            result.update(probabilities=stats["probabilities"],expected_net=stats["expected_net"])
            if len(durations)==len(nets) and durations:
                result["expected_holding_seconds"]=str(sum(durations)/len(durations))
            if len(increments)==len(nets):
                delta=_distribution(increments)
                result["hold_comparison"]=dict(probability_improves=delta["probabilities"]["profit"],
                    probability_worsens=delta["probabilities"]["loss"],probability_unchanged=delta["probabilities"]["flat"],
                    expected_incremental_net=delta["expected_net"])
        return result

    def _freeze(self,ident,episode,reference,context,stage,now):
        feature=context["market"]
        base=dict(version=VERSION,instrument=reference.contract.instrument,feed=reference.feed,
                  session_kind=reference.session_kind,pattern=episode["pattern"],
                  costs=episode["costs"],gap_seconds=episode["gap_seconds"],
                  cutoff_offset_seconds=episode["cutoff_offset_seconds"],
                  window=episode["window"],minimum=episode["minimum"],
                  stage=stage,market=dict(version=feature["version"],labels=feature["labels"]))
        if context.get("trade_state") is not None:
            base["trade_state"]=context["trade_state"]["profile"]
        if "entry_trigger" in episode:
            base["entry_trigger"]=episode["entry_trigger"]
        if "exit_trigger" in episode:
            base["exit_trigger"]=episode["exit_trigger"]
        exit_now=None
        independent=episode.get("holding_basis")=="sell_now"
        if independent:
            base.update(holding_basis="sell_now",incremental_cost=episode["incremental_cost"])
        if "continuation_scope" in episode:
            base.update(holding_scope="multi_session",continuation_scope=episode["continuation_scope"],
                        carry_per_session=episode["carry_per_session"],
                        max_sessions=episode["max_sessions"],sessions_elapsed=episode["sessions_elapsed"])
        if stage=="hold":
            if independent:
                # Relative reference value, not total profit since purchase.
                exit_now=(reference.bid-Decimal(episode["entry"]["bid"]))*episode["factor"]
                exit_now-=Decimal(episode.get("carry_per_session","0"))*episode.get("sessions_elapsed",0)
            else:
                exit_now=_net(episode,reference.bid)
            base.update(exit_progress=episode["progress"],
                        exit_now_state="relative_baseline" if independent else
                        "profit" if exit_now>0 else "loss" if exit_now<0 else "flat")
        variants=[dict(base,comparison="market_all")]
        news=context["news"]
        if news is not None:
            # One matched checkpoint for this base profile in each episode.
            # Subsequent news states cannot add a selectively timed comparison.
            variants.extend((dict(base,comparison="matched_market",news_scope=news["scope"]),
                             dict(base,comparison="market_plus_news",news_scope=news["scope"],news_state=news["state"])))
        result=[]
        if news is not None:
            baseline_id=_id([ident,variants[1]])
            matched=self.db.execute("SELECT payload FROM pattern_forecasts WHERE id=?",(baseline_id,)).fetchone()
            if matched and (json.loads(matched[0])["reference"]!=reference.record()
                            or json.loads(matched[0])["context"]!=context):
                # The earlier matched cohort remains immutable; do not add a
                # later news profile against its earlier market-only forecast.
                variants=variants[:1]
        for variant in variants:
            profile=_json(variant)
            fid=_id([ident,variant])
            old=self.db.execute("SELECT payload FROM pattern_forecasts WHERE id=?",(fid,)).fetchone()
            if old:
                # Count one checkpoint per episode/profile, not every tick.
                result.append(json.loads(old[0]))
                continue
            forecast_session=current_session(reference.event_at) if "continuation_scope" in episode else episode["session"]
            estimate=self._estimate(profile,forecast_session,episode["window"],episode["minimum"],now)
            saved=dict(forecast_id=fid,episode_id=ident,profile=variant,reference=reference.record(),
                       recorded_at=_iso(now),context=context,estimate=estimate,
                       exit_now_net=None if exit_now is None else str(exit_now),
                       order_authorized=False,actual_fills=False)
            if independent:
                saved["net_basis"]="incremental_vs_sell_now"
            self.db.execute("INSERT INTO pattern_forecasts VALUES(?,?,?,?,?,?)",
                            (fid,ident,profile,forecast_session,_iso(now),_json(saved)))
            result.append(saved)
        return result

    def issue(self,history,pattern,*,costs,max_gap,exit_cutoff,window_sessions,min_support,
              conditions=None,news=None,trade_state=None,reevaluate=False,quantity_alternative=False,
              continuation=None):
        """Issue a candidate-specific entry forecast, even with no probability.

        Research-only modeled entry at observed ask. No actual order, fill or
        strategy selection. A single episode cannot overlap another of the same
        exact instrument/session/entry-exit candidate.
        """
        contextual=isinstance(pattern,ContextTrigger)
        independent=isinstance(pattern,HoldingCandidate)
        stage="hold" if independent else "entry"
        if (not isinstance(pattern,(Pattern,ContextTrigger,ContextExitPattern,HoldingCandidate)) or not isinstance(costs,CostEstimate)
                or not isinstance(history,(list,tuple))
                or len(history)!=(1 if contextual else len(pattern.entry)+1)
                or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
                or type(window_sessions) is not int or not 1<=window_sessions<=90
                or type(min_support) is not int or not 1<=min_support<=MAX_SAMPLES):
            raise ValueError("Bounded candidate and learning policy required")
        for q in history:
            self._quote(q)
        q=history[-1]; market=_market(q)
        if independent and q.instrument_type!="stock":
            raise ValueError("Independent holding candidate requires stock evidence")
        if continuation is not None:
            if not independent or q.session_kind!="regular":
                raise ValueError("Explicit bounded regular-stock continuation required")
            continuation=validate_continuation(continuation)
        if (any(_market(x)!=market for x in history)
                or len({x.evidence_id for x in history})!=len(history)):
            raise ValueError("Mixed or duplicate entry evidence")
        if any(not a.available_at<b.event_at or b.event_at-a.event_at>max_gap for a,b in zip(history,history[1:])):
            raise ValueError("Entry sequence has a gap or nonchronological quote")
        if not contextual and "".join(movement(a,b) for a,b in zip(history,history[1:]))!=pattern.entry:
            raise ValueError("Entry pattern not observed")
        cutoff_at=utc(exit_cutoff)
        if not q.available_at<cutoff_at<=q.session_end:
            raise ValueError("Verified exit cutoff required")
        if continuation is not None and cutoff_at!=q.session_end:
            raise ValueError("Multi-session research uses verified session edges")
        if type(quantity_alternative) is not bool:
            raise ValueError("Explicit quantity alternative flag required")
        # Keep legacy primary episode IDs and storage keys unchanged. Other
        # sizes are distinct hypothetical alternatives with their own costs,
        # executable quote sizes and outcome evidence. The forecast's public
        # pattern remains the same; never pool alternatives as extra support.
        storage_pattern=(pattern.name+"|quantity:"+_id(costs.record())
                         if quantity_alternative else pattern.name)
        if continuation is not None:
            storage_pattern+="|multi:"+_id(continuation)
        ident=_id([VERSION,market,storage_pattern,_iso(q.event_at)])
        with self._transaction():
            now=self.ledger._now()
            # A fill consuming any sibling alternative consumes this entry
            # signal for all sizes on the same observation, not just one ID.
            if trade_state is not None and not independent:
                consumed=set(trade_state["consumed_prediction_ids"])
                siblings=self.db.execute("""SELECT f.id FROM pattern_forecasts f
                    JOIN pattern_episodes e ON e.id=f.episode_id
                    WHERE e.market=? AND json_extract(e.payload,'$.pattern')=?
                    AND json_extract(e.payload,'$.entry.event_at')=?""",
                    (market,pattern.name,_iso(q.event_at)))
                if any(fid in consumed for (fid,) in siblings):
                    return dict(status="entry_trigger_already_consumed",order_authorized=False)
            duplicate=self.db.execute("""SELECT id,payload FROM pattern_episodes
                WHERE market=? AND json_extract(payload,'$.pattern')=?
                AND json_extract(payload,'$.entry.event_at')=? AND id!=?""",
                (market,pattern.name,_iso(q.event_at),ident)).fetchall()
            for existing,encoded in duplicate:
                prior=json.loads(encoded)
                if prior["costs"]==costs.record():
                    if ((prior.get("continuation_scope"),prior.get("carry_per_session"),prior.get("max_sessions"))!=
                        ((continuation["scope"],continuation["carry_per_session"],continuation["max_sessions"]) if continuation else (None,None,None))
                            or prior["entry_history"]!=[x.record() for x in history]
                            or prior["gap_seconds"]!=max_gap.total_seconds()
                            or prior["cutoff"]!=_iso(cutoff_at) or prior["window"]!=window_sessions
                            or prior["minimum"]!=min_support):
                        raise ValueError("Conflicting entry retry; original immutable")
                    return dict(status="already_recorded",episode_id=existing,order_authorized=False)
            old=self.db.execute("SELECT payload,status FROM pattern_episodes WHERE id=?",(ident,)).fetchone()
            if old:
                prior=json.loads(old[0])
                if (prior["entry_history"]!=[x.record() for x in history] or prior["costs"]!=costs.record()
                        or prior["gap_seconds"]!=max_gap.total_seconds() or prior["cutoff"]!=_iso(cutoff_at)
                        or prior["window"]!=window_sessions or prior["minimum"]!=min_support):
                    raise ValueError("Conflicting entry retry; original immutable")
                if not reevaluate or old[1]!="open" or prior["observations"]!=0:
                    return dict(status="already_recorded",episode_id=ident,order_authorized=False)
                if not q.available_at<=now<=q.event_at+FRESH or now>=cutoff_at:
                    return dict(status="stale_decision",order_authorized=False)
                start=q.event_at-timedelta(seconds=pattern.lookback_seconds) if contextual else min(history[0].event_at,q.event_at-timedelta(microseconds=1))
                context=self._context(q,start,conditions,news,now)
                if trade_state is not None:
                    if state_profile(trade_state,q,now,stage) is None or (independent and trade_state["quantity"]!=costs.quantity):
                        return dict(status="trade_state_stage_mismatch",order_authorized=False)
                    consumed=set() if independent else set(trade_state["consumed_prediction_ids"])
                    if any(fid in consumed for (fid,) in self.db.execute(
                            "SELECT id FROM pattern_forecasts WHERE episode_id=?",(ident,))):
                        return dict(status="entry_trigger_already_consumed",order_authorized=False)
                    context["trade_state"]=trade_state
                if contextual:
                    feature=context["market"]
                    event=context["news"]
                    if (feature["version"]!=pattern.feature_version or event is None
                            or not event["event_ids"]
                            or any(feature["labels"].get(k)!=v for k,v in pattern.labels)):
                        return dict(status="context_trigger_not_matched",order_authorized=False)
                    # A new profile is a checkpoint in that SAME experiment.
                    # Retain all sampled trigger versions so a later episode
                    # cannot count one of these versions again.
                    prior["trigger_news_ids"]=sorted(set(prior["trigger_news_ids"])|set(event["event_ids"]))
                    self.db.execute("UPDATE pattern_episodes SET payload=? WHERE id=?",(_json(prior),ident))
                count=self.db.execute("SELECT count(*) FROM pattern_forecasts WHERE episode_id=?",(ident,)).fetchone()[0]
                if count>MAX_PROFILES-3:
                    return dict(status="bounded_checkpoint_limit",order_authorized=False)
                return dict(status="entry_reevaluated",episode_id=ident,
                            forecasts=self._freeze(ident,prior,q,context,stage,now),
                            order_authorized=False)
            if not q.available_at<=now<=q.event_at+FRESH or now>=cutoff_at:
                raise ValueError("Cannot issue stale or retrospective entry")
            if (q.bid_size if independent else min(q.bid_size,q.ask_size))<costs.quantity:
                return dict(status="exit_now_size_unverified" if independent else "insufficient_entry_size",order_authorized=False)
            if self.db.execute("SELECT 1 FROM pattern_episodes WHERE market=? AND pattern=? AND status IN ('open','unresolved')",
                               (market,storage_pattern)).fetchone():
                return dict(status="prior_episode_open_or_unresolved",order_authorized=False)
            if self.db.execute("SELECT count(*) FROM pattern_episodes WHERE market=? AND status='open'",(market,)).fetchone()[0]>=MAX_PROFILES:
                return dict(status="bounded_candidate_limit",order_authorized=False)
            # Exclude a new entry using pre-close movement from an earlier episode.
            prior=self.db.execute("SELECT payload FROM pattern_episodes WHERE market=? AND pattern=? AND status='resolved' ORDER BY recorded_at DESC LIMIT 1",
                                  (market,storage_pattern)).fetchone()
            if prior and history[0].event_at<_instant(json.loads(prior[0])["last"]["event_at"]):
                return dict(status="overlapping_entry_sequence",order_authorized=False)
            start=q.event_at-timedelta(seconds=pattern.lookback_seconds) if contextual else min(history[0].event_at,q.event_at-timedelta(microseconds=1))
            if contextual and (conditions is None or news is None):
                return dict(status="context_trigger_unknown",order_authorized=False)
            context=self._context(q,start,conditions,news,now)
            if trade_state is not None:
                if state_profile(trade_state,q,now,stage) is None or (independent and trade_state["quantity"]!=costs.quantity):
                    return dict(status="trade_state_stage_mismatch",order_authorized=False)
                context["trade_state"]=trade_state
            if contextual:
                feature=context["market"]
                event=context["news"]
                if (feature["version"]!=pattern.feature_version
                        or any(k not in feature["labels"] or feature["labels"][k]=="unknown"
                               for k,v in pattern.labels)):
                    return dict(status="context_trigger_unknown",order_authorized=False)
                if (any(feature["labels"][k]!=v for k,v in pattern.labels)
                        or event is None or not event["event_ids"]):
                    return dict(status="context_trigger_not_matched",order_authorized=False)
                # A single news version cannot create repeated samples for
                # the same candidate in this instrument/session.
                for (encoded,) in self.db.execute(
                        "SELECT payload FROM pattern_episodes WHERE market=? AND pattern=?",
                        (market,storage_pattern)):
                    old_ids=json.loads(encoded).get("trigger_news_ids",[])
                    if set(old_ids)&set(event["event_ids"]):
                        return dict(status="context_trigger_already_sampled",order_authorized=False)
            episode=dict(pattern=pattern.name,exit_pattern=None if isinstance(pattern.exit,ContextExit) else pattern.exit,entry=q.record(),
                         entry_history=[x.record() for x in history],last=q.record(),progress="",
                         session=current_session(q.event_at),factor=q.contract.multiplier*costs.quantity,
                         cutoff=_iso(cutoff_at),cutoff_offset_seconds=(q.session_end-cutoff_at).total_seconds(),
                         gap_seconds=max_gap.total_seconds(),costs=costs.record(),window=window_sessions,
                         minimum=min_support,recorded_at=_iso(now),observations=0)
            if independent:
                episode.update(holding_basis="sell_now",incremental_cost=pattern.incremental_cost)
            if continuation is not None:
                episode.update(continuation_scope=continuation["scope"],carry_per_session=continuation["carry_per_session"],
                               max_sessions=continuation["max_sessions"],sessions_elapsed=0,
                               session_transitions=[])
            if isinstance(pattern.exit,ContextExit):
                episode["exit_trigger"]=pattern.exit.record()
            if contextual:
                episode.update(entry_trigger=pattern.record(),trigger_news_ids=context["news"]["event_ids"],
                               trigger_context=context)
            self.db.execute("INSERT INTO pattern_episodes VALUES(?,?,?,?,?,?,?)",
                            (ident,market,storage_pattern,episode["session"],_iso(now),"open",_json(episode)))
            forecasts=self._freeze(ident,episode,q,context,stage,now)
            return dict(status="holding_issued" if independent else "issued",episode_id=ident,forecasts=forecasts,order_authorized=False)

    def hold(self,ident,reference,*,conditions=None,news=None,trade_state=None):
        """Freeze hold-versus-exit-now comparison at an observed open episode.

        One checkpoint per conditional profile per episode. Same-condition
        repeats return the original forecast; distinct observed conditions
        can create new checkpoints. Compare future rule exit to immediate bid.
        """
        self._quote(reference)
        with self._transaction():
            now=self.ledger._now()
            row=self.db.execute("SELECT market,status,payload FROM pattern_episodes WHERE id=?",(ident,)).fetchone()
            if not row or row[0]!=_market(reference) or row[1]!="open":
                raise ValueError("Expected matching open research episode")
            ep=json.loads(row[2])
            if (reference.record()!=ep["last"] or (ep["observations"]<1 and trade_state is None and ep.get("holding_basis")!="sell_now")
                    or not reference.available_at<=now<=reference.event_at+FRESH
                    or now>=_instant(ep["cutoff"])):
                raise ValueError("Hold forecast requires latest fresh continuation")
            if reference.bid_size<ep["costs"]["quantity"]:
                return dict(status="exit_now_size_unverified",order_authorized=False)
            start=min(_instant(ep["entry"]["event_at"]),reference.event_at-timedelta(microseconds=1))
            context=self._context(reference,start,conditions,news,now)
            if trade_state is not None:
                profile=state_profile(trade_state,reference,now,"hold")
                fill=trade_state.get("last_fill") or {}
                # A modeled episode is not proof of actual ownership. Only
                # condition a hold sample on a BUY linked to this episode's
                # original entry prediction and exact quantity.
                entries={fid for fid,encoded in self.db.execute(
                    "SELECT id,payload FROM pattern_forecasts WHERE episode_id=?",(ident,))
                    if json.loads(encoded)["profile"]["stage"]=="entry"}
                independent=ep.get("holding_basis")=="sell_now"
                # Complex lot histories may be linked to a purchase episode
                # only when all remaining shares belong to that exact
                # original full-size acquisition. Otherwise use a standalone
                # stock sell-now candidate at the reconciled residual size.
                lots=trade_state.get("remaining_lots")
                complex_lineage=lots is not None and (
                    len(lots)!=1 or not entries.intersection(lots[0].get("prediction_ids",[]))
                    or lots[0]["quantity"]!=ep["costs"]["quantity"]
                    or fill.get("order_filled_quantity")!=ep["costs"]["quantity"]
                    or fill.get("requested_quantity")!=ep["costs"]["quantity"]
                    or fill.get("quantity")!=ep["costs"]["quantity"])
                if (profile is None or trade_state["quantity"]!=ep["costs"]["quantity"]
                        or (not independent and (complex_lineage or fill.get("action")!="BUY"
                        or not entries.intersection(fill.get("prediction_ids",[]))))):
                    return dict(status="trade_state_episode_unmatched",order_authorized=False)
                context["trade_state"]=trade_state
            count=self.db.execute("SELECT count(*) FROM pattern_forecasts WHERE episode_id=?",(ident,)).fetchone()[0]
            if count>MAX_PROFILES-3:
                return dict(status="bounded_checkpoint_limit",order_authorized=False)
            return dict(status="hold_comparison",episode_id=ident,
                        forecasts=self._freeze(ident,ep,reference,context,"hold",now),order_authorized=False)

    def _finish(self,ident,ep,now,status,reason,exit_quote=None):
        net=_net(ep,exit_quote.bid) if status=="resolved" else None
        exit_record=exit_quote.record() if exit_quote else None
        ep["terminal"]=dict(status=status,reason=reason,exit=exit_record,
                            net=None if net is None else str(net),evaluated_at=_iso(now))
        if ep.get("holding_basis")=="sell_now":
            ep["terminal"]["net_basis"]="incremental_vs_initial_sell_now"
        self.db.execute("UPDATE pattern_episodes SET status=?,payload=? WHERE id=?",
                        (status,_json(ep),ident))
        for fid,encoded in self.db.execute("SELECT id,payload FROM pattern_forecasts WHERE episode_id=?",(ident,)).fetchall():
            f=json.loads(encoded); valid=status=="resolved" and exit_quote.event_at>_instant(f["recorded_at"])
            observed=net if valid else None
            delta=observed-Decimal(f["exit_now_net"]) if valid and f["exit_now_net"] is not None else None
            independent=ep.get("holding_basis")=="sell_now"
            if independent:
                # Each checkpoint grades its own sell-now bid, not a
                # fabricated acquisition cost or the earlier checkpoint.
                observed=delta
            probs=f["estimate"]["probabilities"]
            brier=None
            if valid and probs is not None:
                label=LABELS[outcome_contribution(observed)[0]]
                brier=str(sum((Decimal(p)-int(k==label))**2 for k,p in probs.items()))
            comparison=f["estimate"]["hold_comparison"]
            hold_brier=None
            if delta is not None and comparison is not None:
                p=Decimal(comparison["probability_improves"])
                hold_brier=str((p-int(delta>0))**2)
            grade=dict(status="resolved" if valid else "unresolved",
                       reason=("exit_not_after_forecast" if status=="resolved" and not valid else reason),
                       net=None if observed is None else str(observed),
                       incremental_net=None if delta is None else str(delta),
                       brier=brier,hold_improvement_brier=hold_brier,
                       holding_seconds=(exit_quote.available_at-_instant(ep["entry"]["available_at"])).total_seconds() if valid else None,
                       exit=exit_record,actual_fills=False,order_authorized=False)
            if independent:
                grade["net_basis"]="incremental_vs_sell_now"
                grade["holding_seconds"]=(exit_quote.available_at-_instant(f["reference"]["available_at"])).total_seconds() if valid else None
                if "continuation_scope" in ep:
                    grade["holding_sessions"]=ep["sessions_elapsed"]-f["profile"]["sessions_elapsed"] if valid else None
            self.db.execute("INSERT INTO pattern_grades VALUES(?,?,?)",(fid,_iso(now),_json(grade)))

    def evaluate_context_exit(self,reference,trigger,*,as_of,conditions=None,news=None):
        """Return a causal, research-only assessment bound to the exact quote.

        Caller verifies the classifier labels describe the canonical relevant
        news versions. Missing/incompatible evidence cannot count as no exit.
        The clock is explicitly bounded by the actual decision clock.
        """
        self._quote(reference)
        if not isinstance(trigger,ContextExit):
            raise ValueError("Expected explicit contextual exit")
        now=utc(as_of)
        if not reference.available_at<=now<=min(self.ledger._now(),reference.event_at+FRESH):
            raise ValueError("Context exit requires a fresh decision clock")
        result=dict(status="unknown",reference=reference.record(),trigger=trigger.record(),
                    evaluated_at=_iso(now),context=None,actual_fills=False,order_authorized=False)
        if conditions is None or news is None:
            return result
        start=reference.event_at-timedelta(seconds=trigger.lookback_seconds)
        context=self._context(reference,start,conditions,news,now)
        result["context"]=context
        feature=context["market"]
        if (feature["version"]!=trigger.feature_version
                or any(k not in feature["labels"] or feature["labels"][k]=="unknown"
                       for k,v in trigger.labels)):
            return result
        matched=all(feature["labels"][k]==v for k,v in trigger.labels)
        if matched and not context["news"]["event_ids"]:
            return result  # conflicting feature and canonical event evidence
        result["status"]="matched" if matched else "not_matched"
        return result

    def observe(self,q,*,exit_context=None):
        """Consume next verified quote, including after abstentions.

        Caller supplies the full ordered eligible stream; no future or
        retrospective issuance. Late receipts may grade a frozen forecast.
        """
        self._quote(q)
        with self._transaction():
            now=self.ledger._now()
            if q.available_at>now:
                raise ValueError("Future quote")
            result=[]
            rows=self.db.execute("SELECT id,payload FROM pattern_episodes WHERE market=? AND status='open' ORDER BY id LIMIT ?",
                                 (_market(q),MAX_PROFILES+1)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise ValueError("Unbounded active candidate set")
            for ident,encoded in rows:
                ep=json.loads(encoded); prev=ep["last"]
                if q.record()==prev:
                    continue
                if q.event_at<=_instant(prev["event_at"]) or q.available_at<=_instant(prev["available_at"]):
                    raise ValueError("Conflicting or out-of-order quote; reconcile stream")
                reason=None
                if q.event_at<=_instant(ep["recorded_at"]):
                    reason="precommit_observation"
                elif q.available_at>=_instant(ep["cutoff"]):
                    reason="exit_cutoff_reached"
                elif (q.event_at<=_instant(prev["available_at"]) or
                      (q.event_at-_instant(prev["event_at"])).total_seconds()>ep["gap_seconds"]):
                    reason="gap_while_open"
                if reason:
                    self._finish(ident,ep,now,"unresolved",reason)
                    result.append(dict(episode_id=ident,status="unresolved",reason=reason))
                    continue
                ep["progress"]=(ep["progress"]+movement(_prices(prev),q))[-MAX_PATTERN:]
                ep["last"]=q.record()
                ep["observations"]+=1
                assessment=None
                if "exit_trigger" in ep:
                    cfg=ep["exit_trigger"]
                    trigger=ContextExit(cfg["feature_version"],tuple(cfg["labels"].items()),
                                        cfg["lookback_seconds"])
                    # A catch-up observation may grade only with context
                    # available at receipt; never borrow a later headline.
                    inputs=exit_context(q,trigger) if exit_context else None
                    if inputs is not None:
                        try:
                            assessment=self.evaluate_context_exit(q,trigger,**inputs)
                        except (ValueError,TypeError,KeyError):
                            # Invalid or late evidence cannot establish the first exit.
                            assessment=None
                    if assessment is not None:
                        ep["last_exit_assessment"]=assessment
                    if assessment is None or assessment["status"]=="unknown":
                        self._finish(ident,ep,now,"unresolved","context_exit_unknown")
                        result.append(dict(episode_id=ident,status="unresolved",reason="context_exit_unknown"))
                        continue
                    exiting=assessment["status"]=="matched"
                    terminal_reason="first_contextual_exit"
                else:
                    exiting=ep["progress"].endswith(ep["exit_pattern"])
                    terminal_reason="first_exit_pattern"
                if exiting:
                    if q.bid_size<ep["costs"]["quantity"]:
                        self._finish(ident,ep,now,"unresolved","insufficient_exit_size",q)
                        result.append(dict(episode_id=ident,status="unresolved",reason="insufficient_exit_size"))
                    else:
                        self._finish(ident,ep,now,"resolved",terminal_reason,q)
                        result.append(dict(episode_id=ident,status="resolved"))
                else:
                    self.db.execute("UPDATE pattern_episodes SET payload=? WHERE id=?",(_json(ep),ident))
                    result.append(dict(episode_id=ident,status="open"))
            return result

    def reevaluate_context_exits(self,q,*,exit_context):
        """Review terminal context on the same still-fresh quote.

        No new movement, observation count, cursor or price grade is invented.
        Existing grade clock rules apply even when a contextual exit matches.
        """
        self._quote(q)
        with self._transaction():
            now=self.ledger._now()
            if not q.available_at<=now<=q.event_at+FRESH:
                return []
            outcomes=[]
            rows=self.db.execute("SELECT id,payload FROM pattern_episodes WHERE market=? AND status='open' ORDER BY id LIMIT ?",
                                 (_market(q),MAX_PROFILES+1)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise ValueError("Unbounded active candidate set")
            for ident,encoded in rows:
                ep=json.loads(encoded)
                if (ep["last"]!=q.record() or "exit_trigger" not in ep
                        or now<=_instant(ep["recorded_at"]) or now>=_instant(ep["cutoff"])):
                    continue
                cfg=ep["exit_trigger"]
                trigger=ContextExit(cfg["feature_version"],tuple(cfg["labels"].items()),cfg["lookback_seconds"])
                assessment=None
                try:
                    assessment=self.evaluate_context_exit(q,trigger,**exit_context(q,trigger))
                except (ValueError,TypeError,KeyError):
                    pass
                if assessment is not None:
                    ep["last_exit_assessment"]=assessment
                if assessment is None or assessment["status"]=="unknown":
                    self._finish(ident,ep,now,"unresolved","context_exit_unknown")
                    outcomes.append(dict(episode_id=ident,status="unresolved",reason="context_exit_unknown"))
                elif assessment["status"]=="matched":
                    if q.event_at<=_instant(ep["recorded_at"]):
                        self._finish(ident,ep,now,"unresolved","no_post_forecast_exit_quote",q)
                        outcomes.append(dict(episode_id=ident,status="unresolved",reason="no_post_forecast_exit_quote"))
                    elif q.bid_size<ep["costs"]["quantity"]:
                        self._finish(ident,ep,now,"unresolved","insufficient_exit_size",q)
                        outcomes.append(dict(episode_id=ident,status="unresolved",reason="insufficient_exit_size"))
                    else:
                        self._finish(ident,ep,now,"resolved","first_contextual_exit",q)
                        outcomes.append(dict(episode_id=ident,status="resolved"))
                else:
                    self.db.execute("UPDATE pattern_episodes SET payload=? WHERE id=?",(_json(ep),ident))
            return outcomes

    def close_stock_session(self,market,*,continuation,next_market,evidence_id,continuity_id):
        """Preserve only eligible research episodes at a verified session edge.

        The manifest supplies the next exact market; the calendar verifies
        adjacency independently. No actual holding permission is created.
        """
        with self._transaction():
            now=self.ledger._now()
            instrument,feed,kind,opened,closed=json.loads(market)
            day=_instant(opened).astimezone(ET).date()
            bounds=session_hours(day)
            if (not instrument.startswith("equity:") or kind!="regular" or
                    not bounds or tuple(map(utc,bounds))!=(_instant(opened),_instant(closed))
                    or now<_instant(closed)):
                raise ValueError("Verified completed stock session required")
            if next_market is not None:
                if next_market!=adjacent_market(market):
                    raise ValueError("Expected adjacent exchange session")
            rows=self.db.execute("SELECT id,payload FROM pattern_episodes WHERE market=? AND status='open' ORDER BY id LIMIT ?",
                                 (market,MAX_PROFILES+1)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise ValueError("Unbounded active candidate set")
            result=dict(carried=0,unresolved=0)
            for ident,encoded in rows:
                ep=json.loads(encoded)
                eligible=(continuation is not None and ep.get("continuation_scope")==continuation["scope"]
                          and ep.get("carry_per_session")==continuation["carry_per_session"]
                          and ep.get("max_sessions")==continuation["max_sessions"]
                          and next_market is not None
                          and ep["sessions_elapsed"]+1<ep["max_sessions"]
                          and _instant(closed)-_instant(ep["last"]["event_at"])<=timedelta(seconds=ep["gap_seconds"])
                          and _instant(ep["last"]["available_at"])<=_instant(closed))
                if eligible:
                    # Keep the same episode and forecasts, and await proof
                    # of the next opening quote. No overnight quote invented.
                    ep["awaiting_market"]=next_market
                    ep["close_coverage_id"]=evidence_id
                    ep["continuity_id"]=continuity_id
                    self.db.execute("UPDATE pattern_episodes SET payload=? WHERE id=?",(_json(ep),ident))
                    result["carried"]+=1
                else:
                    ep["interruption_evidence_id"]=evidence_id
                    self._finish(ident,ep,now,"unresolved","session_ended_without_verified_exit")
                    result["unresolved"]+=1
            return result

    def resume_stock_session(self,q,*,continuation,evidence_id,continuity_id,exit_context=None):
        """Join only the first observed quote of a matching next session.

        Cross-session price differences affect net value and carry; they
        never become a fabricated intraday movement candle.
        """
        self._quote(q)
        with self._transaction():
            now=self.ledger._now()
            market=_market(q)
            rows=self.db.execute("""SELECT id,payload FROM pattern_episodes
                WHERE status='open' AND json_extract(payload,'$.awaiting_market')=?
                ORDER BY id LIMIT ?""",(market,MAX_PROFILES+1)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise ValueError("Unbounded continuation set")
            result=[]
            for ident,encoded in rows:
                ep=json.loads(encoded)
                if (continuation is None or q.instrument_type!="stock" or q.session_kind!="regular"
                        or ep.get("continuity_id")!=continuity_id
                        or ep.get("continuation_scope")!=continuation["scope"]
                        or ep["carry_per_session"]!=continuation["carry_per_session"]
                        or ep["max_sessions"]!=continuation["max_sessions"]
                        or q.available_at>now or q.event_at<=_instant(ep["last"]["available_at"])
                        or q.event_at-q.session_start>timedelta(seconds=ep["gap_seconds"])):
                    ep["interruption_evidence_id"]=evidence_id
                    self._finish(ident,ep,now,"unresolved","unverified_session_continuation")
                    result.append(dict(episode_id=ident,status="unresolved",reason="unverified_session_continuation"))
                    continue
                # The next quote is a real observation. Set the session
                # reference but reset the intraday sequence at the boundary.
                ep["session_transitions"].append(dict(previous=ep["last"],opening=q.record(),
                    close_coverage_id=ep.pop("close_coverage_id"),opening_evidence_id=evidence_id))
                ep.pop("awaiting_market")
                ep["last"]=q.record()
                ep["progress"]=""
                ep["sessions_elapsed"]+=1
                ep["cutoff"]=_iso(q.session_end)
                ep["observations"]+=1
                self.db.execute("UPDATE pattern_episodes SET market=?,payload=? WHERE id=?", (market,_json(ep),ident))
                # Context can terminate at the opening quote without a
                # price movement. Apply the same causal evidence rules.
                if "exit_trigger" in ep:
                    cfg=ep["exit_trigger"]
                    trigger=ContextExit(cfg["feature_version"],tuple(cfg["labels"].items()),cfg["lookback_seconds"])
                    assessment=None
                    try:
                        inputs=exit_context(q,trigger) if exit_context else None
                        if inputs is not None:
                            assessment=self.evaluate_context_exit(q,trigger,**inputs)
                    except (ValueError,TypeError,KeyError):
                        pass
                    if assessment is not None:
                        ep["last_exit_assessment"]=assessment
                    if assessment is None or assessment["status"]=="unknown":
                        self._finish(ident,ep,now,"unresolved","context_exit_unknown")
                        result.append(dict(episode_id=ident,status="unresolved",reason="context_exit_unknown"))
                        continue
                    if assessment["status"]=="matched":
                        status="resolved" if q.bid_size>=ep["costs"]["quantity"] else "unresolved"
                        reason="first_contextual_exit" if status=="resolved" else "insufficient_exit_size"
                        self._finish(ident,ep,now,status,reason,q)
                        result.append(dict(episode_id=ident,status=status,reason=reason))
                        continue
                    self.db.execute("UPDATE pattern_episodes SET payload=? WHERE id=?",(_json(ep),ident))
                result.append(dict(episode_id=ident,status="open",reason="verified_session_continuation"))
            return result

    def interrupt(self,market,*,reason,evidence_id):
        """Record uncertainty, not a fabricated exit or verified coverage."""
        if reason not in ("ineligible_capture","conflicting_capture","out_of_order_capture",
                          "session_ended_without_verified_exit","unverified_session_capture"):
            raise ValueError("Explicit interruption reason required")
        if not _label(evidence_id):
            raise ValueError("Evidence reference required")
        with self._transaction():
            now=self.ledger._now()
            rows=self.db.execute("""SELECT id,payload FROM pattern_episodes WHERE status='open'
                AND (market=? OR json_extract(payload,'$.awaiting_market')=?) ORDER BY id LIMIT ?""",
                                 (market,market,MAX_PROFILES+1)).fetchall()
            if len(rows)>MAX_PROFILES:
                raise ValueError("Unbounded active candidate set")
            for ident,encoded in rows:
                ep=json.loads(encoded)
                ep["interruption_evidence_id"]=evidence_id
                self._finish(ident,ep,now,"unresolved",reason)
            return len(rows)

    def expire(self,ident,*,coverage_id,through):
        """Close a research outcome as unknown after verified stream coverage.
        Not an execution or a claim that a real position was closed.
        """
        if not _label(coverage_id):
            raise ValueError("Verified stream coverage reference required")
        through=utc(through)
        with self._transaction():
            now=self.ledger._now()
            row=self.db.execute("SELECT status,payload FROM pattern_episodes WHERE id=?",(ident,)).fetchone()
            if not row:
                raise ValueError("Unknown episode")
            if row[0]!="open":
                return row[0]
            ep=json.loads(row[1])
            if not _instant(ep["cutoff"])<=through<=now:
                raise ValueError("Expiry not yet covered")
            ep["coverage_end"]=dict(id=coverage_id,through=_iso(through))
            self._finish(ident,ep,now,"unresolved","no_observed_exit_before_cutoff")
            return "unresolved"

    def report(self,ident):
        row=self.db.execute("SELECT status,payload FROM pattern_episodes WHERE id=?",(ident,)).fetchone()
        if not row:
            raise ValueError("Unknown episode")
        forecasts=[dict(forecast=json.loads(f),grade=json.loads(g) if g else None)
                   for f,g in self.db.execute("""SELECT f.payload,g.payload FROM pattern_forecasts f
                      LEFT JOIN pattern_grades g ON g.forecast_id=f.id WHERE f.episode_id=? ORDER BY f.recorded_at,f.id""",(ident,))]
        return dict(episode_id=ident,status=row[0],episode=json.loads(row[1]),forecasts=forecasts,
                    independent_validation=False,method_selected=False,actual_fills=False,order_authorized=False)

    def prune(self):
        """Use existing six-calendar-month retention; never modify raw source."""
        with self._transaction():
            now=self.ledger._now()
            boundary=_iso(_instant(cutoff(now)))
            self.db.execute("PRAGMA secure_delete=ON")
            return self.db.execute("""DELETE FROM pattern_episodes
                WHERE recorded_at<? OR json_extract(payload,'$.entry_history[0].event_at')<?""",
                (boundary,boundary)).rowcount
