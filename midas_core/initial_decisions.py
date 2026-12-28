"""Minimal experimental decisions; no broker, order intent, or activation.

Trusted callers supply independently verified evidence and actual clock.
A decision is a versioned observation for Joe/Ben, not an executable packet.
"""
from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation
from midas_core.trade_opportunity import VerifiedQuote,CostEstimate,FRESH,_decimal,_id
from midas_core.trade_pattern_research import Pattern,movement
from midas_core.prospective_outcome_ledger import Observation,_iso
from midas_core.session_calendar import ET,session_hours
from midas_core.pythagoras import utc

VERSION="initial-experiment.v1"
PATTERN=Pattern("DU","D")
TYPES=("spy_0dte","fmp","buy_hold")


def _previous_session(day):
    day-=timedelta(days=1)
    while session_hours(day) is None:
        day-=timedelta(days=1)
    return day


def _time(value):
    return utc(datetime.fromisoformat(value))


def decide(trade_type,quotes,*,as_of,provenance,position,scope_id,
           exit_cutoff=None,max_gap=None,costs=None,entry_budget=None,
           admission=None,daily_closes=(),daily_scope_id=None,
           overnight_authorization_id=None,forecast=None):
    """Return one candidate's timestamped BUY/HOLD/SELL/NO TRADE.

    A positive one-unit entry budget is independently established by the
    caller (available funds AND remaining approved risk, not an account
    balance). Position is a fresh, independently reconciled paper inventory
    record even when flat; held quantity is never guessed. Scope references
    are evidence lineage, not proof of authenticity. A missing or invalid
    input causes abstention/review exception, not permission to hold.
    """
    now=utc(as_of)
    if trade_type not in TYPES or provenance not in ("synthetic","forward_observation"):
        raise ValueError("Explicit experiment type and provenance required")
    result=dict(version=VERSION,trade_type=trade_type,as_of=_iso(now),
                provenance=provenance,paper_only=True,order_authorized=False,
                actual_fills=False,action="NO TRADE",reason="",instrument=None,
                symbol=None,quantity=None,quantity_unit=None,entry_limit=None,
                exit_reference_bid=None,exit_cutoff=None,pattern=PATTERN.name,
                expected_net=None,probability_net_profit=None,
                evidence_ids=[],position_review_id=None,review_required=False,
                candidate_scope_id=scope_id)
    def finish(reason,action="NO TRADE",review=False,quantity=None):
        result.update(action=action,reason=reason,review_required=review,
                      quantity=quantity)
        result["decision_id"]=_id(result)
        return result
    held=None
    try:
        if not isinstance(scope_id,str) or not scope_id.strip():
            return finish("unverified_instrument_scope",review=True)
        if not isinstance(quotes,(tuple,list)) or not 1<=len(quotes)<=10000 or any(
                not isinstance(q,VerifiedQuote) for q in quotes):
            return finish("missing_verified_quotes",review=True)
        q=quotes[-1]
        result.update(instrument=q.contract.instrument,symbol=q.contract.provider_id,
                      quantity_unit=q.quantity_unit,
                      evidence_ids=[q.evidence_id])
        if ((trade_type=="spy_0dte" and q.instrument_type!="option") or
                (trade_type!="spy_0dte" and q.instrument_type!="stock")):
            return finish("instrument_type_mismatch",review=True)
        if (not isinstance(position,dict) or position["paper_only"] is not True
                or position["provenance"]!=provenance
                or position["instrument"]!=q.contract.instrument
                or not isinstance(position["review_id"],str) or not position["review_id"].strip()
                or position["coverage_verified"] is not True
                or not now-FRESH<=_time(position["observed_at"])<=now):
            return finish("unverified_position",review=True)
        held,available=position["quantity"],position["available_quantity"]
        if type(held) is not int or type(available) is not int or not 0<=available<=held:
            return finish("invalid_position_quantity",review=True)
        result["position_review_id"]=position["review_id"]
        if (q.provenance!=provenance or not q.available_at<=now<=q.event_at+FRESH
                or not q.session_start<=now<q.session_end):
            return finish("stale_or_outside_session",review=bool(held))
        result["exit_reference_bid"]=str(q.bid)
        def sell(reason):
            if not held or available!=held or q.bid_size<held:
                return finish("exit_unavailable:"+reason,review=True)
            return finish(reason,"SELL",quantity=held)
        # Closing deadlines are supplied independently, never inferred from
        # a guessed broker exercise deadline or from historical observations.
        if trade_type!="buy_hold":
            if exit_cutoff is None:
                return finish("unverified_exit_cutoff",review=bool(held))
            cutoff=utc(exit_cutoff)
            if not q.session_start<cutoff<=q.session_end:
                return finish("invalid_exit_cutoff",review=bool(held))
            result["exit_cutoff"]=_iso(cutoff)
            if now>=cutoff:
                return sell("mandatory_exit_cutoff") if held else finish("entry_cutoff_reached")
        # Daily baseline is a separate completed-close signal, evaluated
        # against a current executable quote in the NEXT regular session.
        if trade_type=="buy_hold":
            if q.session_kind!="regular" or not isinstance(daily_scope_id,str) or not daily_scope_id.strip():
                return finish("unverified_daily_close_scope",review=bool(held))
            need=2 if held else 3
            if not isinstance(daily_closes,(list,tuple)) or len(daily_closes)<need:
                return finish("missing_daily_closes",review=bool(held))
            closes=daily_closes[-need:]
            last_day=_previous_session(now.astimezone(ET).date())
            days=[last_day]
            for _ in range(need-1):
                days.insert(0,_previous_session(days[0]))
            for obs,day in zip(closes,days):
                if (not isinstance(obs,Observation) or obs.instrument!=q.contract.instrument
                        or obs.session_kind!="regular" or obs.feed!=closes[-1].feed
                        or obs.price_basis!=closes[-1].price_basis
                        or utc(obs.event_at)!=utc(session_hours(day)[1])
                        or not utc(obs.event_at)<=utc(obs.available_at)<=now):
                    return finish("invalid_or_incomplete_daily_closes",review=bool(held))
            if len({o.observation_id for o in closes})!=need:
                return finish("duplicate_daily_evidence",review=bool(held))
            result["daily_scope_id"]=daily_scope_id
            result["evidence_ids"]=[o.observation_id for o in closes]+[q.evidence_id]
            prices=[Decimal(str(o.price)) for o in closes]
            states="".join("U" if b>a else "D" if b<a else "F"
                           for a,b in zip(prices,prices[1:]))
            authorized=(isinstance(overnight_authorization_id,str) and bool(overnight_authorization_id.strip()))
            result["overnight_authorization_id"]=overnight_authorization_id
            if held:
                if states==PATTERN.exit:
                    return sell("daily_downward_reversal")
                if not authorized:
                    return finish("stock_holding_authorization_unverified",review=True)
                return finish("daily_exit_signal_absent","HOLD",quantity=held)
            if not authorized:
                return finish("overnight_authorization_required")
        else:
            need=2 if held else 3
            if not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30):
                return finish("unverified_observation_gap",review=bool(held))
            tail=quotes[-need:]
            if len(tail)!=need:
                return finish("insufficient_quote_sequence",review=bool(held))
            if (any((p.contract,p.feed,p.provenance,p.session_kind,p.session_start,p.session_end)!=
                    (q.contract,q.feed,q.provenance,q.session_kind,q.session_start,q.session_end)
                    for p in tail) or len({p.evidence_id for p in tail})!=need
                    or any(not a.available_at<b.event_at<=b.available_at<=now
                           or b.event_at-a.event_at>max_gap for a,b in zip(tail,tail[1:]))):
                return finish("broken_or_mixed_quote_sequence",review=bool(held))
            result["evidence_ids"]=[p.evidence_id for p in tail]
            states="".join(movement(a,b) for a,b in zip(tail,tail[1:]))
            if held:
                return sell("downward_reversal") if states==PATTERN.exit else finish(
                    "exit_signal_absent","HOLD",quantity=held)
        if states!=PATTERN.entry:
            return finish("entry_signal_absent")
        # Admission applies to NEW FMP entries, not liquidation of holdings.
        if trade_type=="fmp":
            if (not isinstance(admission,dict) or admission["verified"] is not True
                    or admission["instrument"]!=q.contract.instrument
                    or admission["provenance"]!=provenance
                    or admission["quote_id"]!=q.evidence_id
                    or admission["session"]!=now.astimezone(ET).date().isoformat()
                    or admission["previous_session"]!=_previous_session(now.astimezone(ET).date()).isoformat()
                    or not isinstance(admission["evidence_id"],str) or not admission["evidence_id"].strip()
                    or not _time(admission["available_at"])<=now):
                return finish("unverified_fmp_admission")
            fl=admission["public_float"]
            prior=_decimal(admission["previous_close"])
            if (type(fl) is not int or not 0<fl<=1000000 or prior<=0
                    or q.ask>=4 or q.bid<prior*Decimal("1.20")):
                return finish("fmp_eligibility_failed")
            result["evidence_ids"].append(admission["evidence_id"])
        if not isinstance(costs,CostEstimate) or costs.quantity!=1 or entry_budget is None:
            return finish("unverified_one_unit_cost_or_budget")
        budget=_decimal(entry_budget)
        exposure=q.ask*q.contract.multiplier+costs.total
        result.update(costs=costs.record(),estimated_purchase_plus_costs=str(exposure),
                      entry_budget=str(budget))
        if exposure>budget or min(q.ask_size,q.bid_size)<1:
            return finish("one_unit_exceeds_budget_or_liquidity")
        # Only reuse an existing frozen estimate for this exact decision.
        # Unsupported or mismatched evidence remains unknown.
        if trade_type!="buy_hold" and forecast is not None:
            try:
                profile=forecast["profile"]
                estimate=forecast["estimate"]
                p=Decimal(str(estimate["probabilities"]["profit"]))
                net=Decimal(str(estimate["expected_net"]))
                if (forecast["order_authorized"] is False and forecast["actual_fills"] is False
                        and forecast["reference"]==q.record()
                        and q.available_at<=_time(forecast["recorded_at"])<=now
                        and profile["instrument"]==q.contract.instrument
                        and profile["feed"]==q.feed and profile["session_kind"]==q.session_kind
                        and profile["pattern"]==PATTERN.name and profile["stage"]=="entry"
                        and profile["comparison"]=="market_all" and profile["costs"]==costs.record()
                        and profile["gap_seconds"]==max_gap.total_seconds()
                        and profile["cutoff_offset_seconds"]==(q.session_end-cutoff).total_seconds()
                        and estimate["status"]=="exploratory" and estimate["unresolved"]==0
                        and type(estimate["resolved"]) is int and type(profile["minimum"]) is int
                        and 0<profile["minimum"]<=estimate["resolved"]
                        and p.is_finite() and 0<=p<=1 and net.is_finite()
                        and isinstance(forecast["forecast_id"],str) and forecast["forecast_id"]):
                    result.update(expected_net=str(net),probability_net_profit=str(p),
                                  forecast_id=forecast["forecast_id"],
                                  estimate_status="exploratory_not_calibrated",
                                  comparison_profile={k:v for k,v in profile.items() if k!="instrument"})
                    result["evidence_ids"].append(forecast["forecast_id"])
            except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation):
                pass
        if result["expected_net"] is not None and Decimal(result["expected_net"])<=0:
            return finish("observed_expected_net_nonpositive")
        result["entry_limit"]=str(q.ask)
        return finish("down_up_experimental_entry","BUY",quantity=1)
    except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation,OverflowError):
        return finish("incomplete_or_inconsistent_evidence",review=True)


def choose_entry(decisions):
    """One eligible candidate is an experimental baseline, not proven best.

    Multiple eligible candidates require comparable evidence-based ranking;
    no arbitrary ticker tie break, no invented expected profit. Existing
    position reviews must be handled independently, never ranked away.
    """
    if not isinstance(decisions,(list,tuple)) or not decisions:
        raise ValueError("Expected candidate decisions")
    first=decisions[0]
    if any((d["trade_type"],d["as_of"],d["provenance"])!=
           (first["trade_type"],first["as_of"],first["provenance"])
           or d["order_authorized"] is not False for d in decisions):
        raise ValueError("Mixed or authorized decisions")
    eligible=[d for d in decisions if d["action"]=="BUY"]
    if len(eligible)==1 and not any(d["review_required"] or d["action"] in ("HOLD","SELL") for d in decisions):
        return eligible[0]
    if (len(eligible)>1 and not any(d["review_required"] or d["action"] in ("HOLD","SELL") for d in decisions)
            and all(d.get("estimate_status")=="exploratory_not_calibrated"
                    and d.get("comparison_profile")==eligible[0].get("comparison_profile")
                    for d in eligible)):
        ranked=sorted(eligible,key=lambda d:Decimal(d["expected_net"]),reverse=True)
        if Decimal(ranked[0]["expected_net"])>Decimal(ranked[1]["expected_net"]):
            return ranked[0]
    result=dict(version=VERSION,trade_type=first["trade_type"],as_of=first["as_of"],
                provenance=first["provenance"],paper_only=True,order_authorized=False,
                actual_fills=False,action="NO TRADE",quantity=None,instrument=None,
                reason="candidate_ranking_unverified" if len(eligible)>1 else "no_independent_entry_selected",
                expected_net=None,probability_net_profit=None,
                review_required=any(d["review_required"] for d in decisions),
                candidate_ids=[d["decision_id"] for d in decisions])
    result["decision_id"]=_id(result)
    return result
