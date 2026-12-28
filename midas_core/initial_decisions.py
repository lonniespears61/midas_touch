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
from midas_core.confirmed_trade_state import state_profile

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


def compare_fixed_pattern(trade_type,quotes,*,as_of,provenance,position,scope_id,
           exit_cutoff=None,max_gap=None,costs=None,entry_budget=None,
           admission=None,daily_closes=(),daily_scope_id=None,
           overnight_authorization_id=None,forecast=None):
    """Inactive fixed-pattern research comparator, never the default decision path.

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



EVIDENCE_VERSION="evidence-driven-decision.v1"


def decide(trade_type,quotes,*,as_of,provenance,position,scope_id,
           exit_cutoff=None,max_gap=None,costs=None,entry_budget=None,
           admission=None,overnight_authorization_id=None,forecast=None,
           rule=None,contextual_exit=None,trade_state=None,trade_state_required=False,**legacy_context):
    """Compare estimated incremental net outcomes using a frozen Pi forecast.

    The trusted caller verifies instrument/position/rule lineage and chooses
    the predeclared context profile, not whichever forecast looks best.
    No fixed market sequence, broker operation or permission to trade.
    Forecast quantities and costs are exact; no linear scaling of evidence.
    The legacy comparator is available ONLY through compare_fixed_pattern.
    """
    now=utc(as_of)
    if trade_type not in TYPES or provenance not in ("synthetic","forward_observation"):
        raise ValueError("Explicit trade type and provenance required")
    result=dict(version=EVIDENCE_VERSION,trade_type=trade_type,as_of=_iso(now),
                provenance=provenance,paper_only=True,order_authorized=False,
                actual_fills=False,action="NO TRADE",reason="",instrument=None,
                symbol=None,quantity=None,quantity_unit=None,entry_limit=None,
                exit_reference_bid=None,exit_cutoff=None,pattern=None,
                expected_net=None,probability_net_profit=None,
                expected_incremental_net=None,probability_holding_better=None,
                evidence_ids=[],position_review_id=None,review_required=False,
                candidate_scope_id=scope_id,rule_id=None)
    def finish(reason,action="NO TRADE",review=False,quantity=None):
        result.update(action=action,reason=reason,review_required=review,quantity=quantity)
        result["decision_id"]=_id(result)
        return result
    def label(value):
        return isinstance(value,str) and bool(value.strip())
    held=None
    try:
        if not label(scope_id) or not isinstance(quotes,(list,tuple)) or not quotes:
            return finish("missing_verified_scope_or_quote",review=True)
        q=quotes[-1]
        if not isinstance(q,VerifiedQuote):
            return finish("missing_verified_quote",review=True)
        result.update(instrument=q.contract.instrument,symbol=q.contract.provider_id,
                      quantity_unit=q.quantity_unit,evidence_ids=[q.evidence_id])
        if q.instrument_type!=("option" if trade_type=="spy_0dte" else "stock"):
            return finish("instrument_type_mismatch",review=True)
        if (not isinstance(position,dict) or position["paper_only"] is not True
                or position["provenance"]!=provenance or position["instrument"]!=q.contract.instrument
                or not label(position["review_id"]) or position["coverage_verified"] is not True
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
        # Existing mandatory closing restrictions override forecasts. A
        # multi-day stock scope requires specific independent authorization.
        overnight=(trade_type!="spy_0dte" and label(overnight_authorization_id))
        cutoff=None
        if exit_cutoff is not None:
            cutoff=utc(exit_cutoff)
            if not q.session_start<cutoff<=q.session_end:
                return finish("invalid_exit_cutoff",review=bool(held))
            result["exit_cutoff"]=_iso(cutoff)
            if now>=cutoff:
                return sell("mandatory_exit_cutoff") if held else finish("entry_cutoff_reached")
        elif not overnight:
            return finish("unverified_exit_cutoff",review=bool(held))
        selected_profile=rule.get("profile") if isinstance(rule,dict) else None
        independent_hold=(bool(held) and isinstance(selected_profile,dict)
                          and selected_profile.get("holding_basis")=="sell_now"
                          and selected_profile.get("stage")=="hold"
                          and q.instrument_type=="stock")
        # An already-owned stock may have no known acquisition lineage.
        # Only an explicitly selected sell-now comparison without a prior
        # action condition can use that unknown history. Inventory and
        # matching hold evidence remain mandatory.
        if (trade_state_required or (isinstance(selected_profile,dict) and "trade_state" in selected_profile)) and not (
                independent_hold and trade_state is None and "trade_state" not in selected_profile):
            actual_profile=state_profile(trade_state,q,now,"hold" if held else "entry")
            if (actual_profile is None or trade_state["snapshot_id"]!=position["review_id"]
                    or trade_state["quantity"]!=held):
                return finish("confirmed_trade_state_unknown",review=True)
            result["trade_state_id"]=trade_state["evidence_id"]
            result["trade_state"]=actual_profile
            result["evidence_ids"].append(trade_state["evidence_id"])
            if not isinstance(selected_profile,dict) or selected_profile.get("trade_state")!=actual_profile:
                return finish("selected_rule_trade_state_mismatch",review=bool(held))
            if forecast is not None:
                if forecast.get("forecast_id") in trade_state["consumed_prediction_ids"]:
                    return finish("prediction_already_consumed_by_fill",review=bool(held))
                if forecast.get("context",{}).get("trade_state")!=trade_state:
                    return finish("forecast_trade_state_evidence_mismatch",review=bool(held))
        multi_hold=independent_hold and selected_profile.get("holding_scope")=="multi_session"
        if multi_hold and (cutoff is not None or not overnight):
            return finish("multi_session_authorization_required",review=True)
        if multi_hold:
            carry=_decimal(selected_profile["carry_per_session"])
            if (q.session_kind!="regular" or not label(selected_profile["continuation_scope"])
                    or carry<0 or type(selected_profile["max_sessions"]) is not int
                    or not 2<=selected_profile["max_sessions"]<=16
                    or type(selected_profile["sessions_elapsed"]) is not int
                    or not 0<=selected_profile["sessions_elapsed"]<selected_profile["max_sessions"]
                    or selected_profile.get("cutoff_offset_seconds")!=0
                    or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
                    or selected_profile.get("gap_seconds")!=max_gap.total_seconds()):
                return finish("multi_session_forecast_unverified",review=True)
        # A selected, historically supported terminal rule can itself
        # recommend an exit. No forecast of future profit is invented at
        # the terminal observation. It must be bound to actual inventory,
        # the frozen hold profile, and the current verified context.
        if held and isinstance(rule,dict) and isinstance(rule.get("profile"),dict) and "exit_trigger" in rule["profile"]:
            selected=rule["profile"]
            if (not label(rule["rule_id"]) or not label(rule["evidence_id"])
                    or rule["trade_type"]!=trade_type or rule["instrument"]!=q.contract.instrument
                    or rule["provenance"]!=provenance or not _time(rule["frozen_at"])<q.event_at
                    or selected["instrument"]!=q.contract.instrument or selected["feed"]!=q.feed
                    or selected["session_kind"]!=q.session_kind or selected["stage"]!="hold"
                    or (not multi_hold and (cutoff is None or selected.get("cutoff_offset_seconds")!=(q.session_end-cutoff).total_seconds()))
                    or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
                    or selected.get("gap_seconds")!=max_gap.total_seconds()
                    or not isinstance(costs,CostEstimate) or costs.quantity!=held
                    or selected["costs"]!=costs.record()
                    or position.get("hold_profile")!=selected
                    or not label(position.get("hold_profile_evidence_id"))):
                return finish("contextual_exit_rule_or_holding_unverified",review=True)
            if (not isinstance(contextual_exit,dict)
                    or contextual_exit.get("order_authorized") is not False
                    or contextual_exit.get("actual_fills") is not False
                    or contextual_exit.get("reference")!=q.record()
                    or contextual_exit.get("pattern")!=selected["pattern"]
                    or contextual_exit.get("trigger")!=selected["exit_trigger"]
                    or not q.available_at<=_time(contextual_exit["evaluated_at"])<=now
                    or contextual_exit.get("status") not in ("matched","not_matched")):
                return finish("contextual_exit_evidence_unknown",review=True)
            event=contextual_exit["context"]["news"]
            feature=contextual_exit["context"]["market"]
            trigger=selected["exit_trigger"]
            evaluated=_time(contextual_exit["evaluated_at"])
            if (not isinstance(event,dict) or not label(event["coverage_id"])
                    or not _time(event["start"])<=q.event_at-timedelta(seconds=trigger["lookback_seconds"])
                    or not q.event_at<=_time(event["through"])<=_time(event["available_at"])<=evaluated
                    or feature["version"]!=trigger["feature_version"]
                    or feature["reference_id"]!=q.evidence_id
                    or not q.available_at<=_time(feature["available_at"])<=evaluated
                    or any(k not in feature["labels"] or feature["labels"][k]=="unknown"
                           for k in trigger["labels"])):
                return finish("contextual_exit_evidence_unknown",review=True)
            matched=all(feature["labels"][k]==v for k,v in trigger["labels"].items())
            if matched!=(contextual_exit["status"]=="matched") or (matched and not event["event_ids"]):
                return finish("contextual_exit_evidence_conflicting",review=True)
            if matched:
                result.update(rule_id=rule["rule_id"],pattern=selected["pattern"],
                              costs=costs.record(),contextual_exit=contextual_exit,
                              estimate_status="selected_terminal_rule_no_new_profit_forecast")
                result["evidence_ids"].extend([rule["evidence_id"],position["hold_profile_evidence_id"],
                                               event["coverage_id"],*feature["evidence_ids"]])
                return sell("selected_contextual_exit_matched")
        # No selected rule means no speculative fallback. The declared
        # profile must have been frozen before the current observation.
        if not isinstance(rule,dict) or not isinstance(forecast,dict):
            return finish("selected_rule_or_forecast_missing",review=bool(held))
        if (not label(rule["rule_id"]) or not label(rule["evidence_id"])
                or rule["trade_type"]!=trade_type or rule["instrument"]!=q.contract.instrument
                or rule["provenance"]!=provenance or not _time(rule["frozen_at"])<q.event_at
                or rule["profile"]!=forecast["profile"]):
            return finish("unverified_frozen_rule_profile",review=bool(held))
        profile=forecast["profile"]
        estimate=forecast["estimate"]
        if (forecast["order_authorized"] is not False or forecast["actual_fills"] is not False
                or not label(forecast["forecast_id"]) or forecast["reference"]!=q.record()
                or not q.available_at<=_time(forecast["recorded_at"])<=now
                or profile["instrument"]!=q.contract.instrument or profile["feed"]!=q.feed
                or profile["session_kind"]!=q.session_kind
                or profile["stage"]!=("hold" if held else "entry")
                or profile["comparison"] not in ("market_all","matched_market","market_plus_news")
                or not isinstance(costs,CostEstimate) or profile["costs"]!=costs.record()
                or not label(profile["pattern"]) or estimate["status"]!="exploratory"
                or type(estimate["unresolved"]) is not int or estimate["unresolved"]!=0
                or type(estimate["resolved"]) is not int or type(profile["minimum"]) is not int
                or not 0<profile["minimum"]<=estimate["resolved"]):
            return finish("forecast_evidence_incompatible_or_insufficient",review=bool(held))
        if cutoff is not None:
            if (profile.get("cutoff_offset_seconds")!=(q.session_end-cutoff).total_seconds()
                    or not isinstance(max_gap,timedelta) or not timedelta(0)<max_gap<=timedelta(minutes=30)
                    or profile.get("gap_seconds")!=max_gap.total_seconds()):
                return finish("forecast_window_mismatch",review=bool(held))
        else:
            # Do not interpret same-session estimates as overnight evidence.
            if not overnight or profile.get("holding_scope")!="multi_session":
                return finish("multi_session_forecast_unverified",review=bool(held))
        if profile["comparison"] in ("matched_market","market_plus_news"):
            news=forecast["context"]["news"]
            if (not isinstance(news,dict) or not label(news["coverage_id"])
                    or news["scope"]!=profile["news_scope"]
                    or not _time(news["through"])<=_time(news["available_at"])<=_time(forecast["recorded_at"])
                    or _time(news["through"])<q.event_at):
                return finish("news_context_unverified",review=bool(held))
            if profile["comparison"]=="market_plus_news" and news["state"]!=profile["news_state"]:
                return finish("news_context_mismatch",review=bool(held))
        net=Decimal(str(estimate["expected_net"]))
        p=Decimal(str(estimate["probabilities"]["profit"]))
        if not net.is_finite() or not p.is_finite() or not 0<=p<=1:
            return finish("invalid_empirical_estimate",review=bool(held))
        if profile.get("holding_basis")=="sell_now" and (not independent_hold or forecast.get("net_basis")!="incremental_vs_sell_now"):
            return finish("independent_hold_basis_unverified",review=True)
        result.update(pattern=profile["pattern"],rule_id=rule["rule_id"],
                      forecast_id=forecast["forecast_id"],expected_net=str(net),
                      probability_net_profit=str(p),estimate_status="exploratory_not_calibrated",
                      comparison_profile={k:v for k,v in profile.items() if k!="instrument"},
                      costs=costs.record(),overnight_authorization_id=overnight_authorization_id)
        result["evidence_ids"].extend([rule["evidence_id"],forecast["forecast_id"]])
        duration=expected_duration(estimate)
        if not held and duration is not None:
            result["expected_holding_seconds"]=str(duration)
        if independent_hold:
            result.update(expected_net=None,probability_net_profit=None,
                          net_basis="incremental_vs_sell_now")
        if held:
            # Compare incremental value, not historical purchase profit. The
            # verifier must match the modeled holding state to actual inventory
            # (including quantity, exit progress and liquidation-profit state).
            if (costs.quantity!=held or available!=held or q.bid_size<held
                    or position.get("hold_profile")!=profile
                    or not label(position.get("hold_profile_evidence_id"))):
                return finish("held_position_forecast_scope_unverified",review=True)
            comparison=estimate["hold_comparison"]
            delta=Decimal(str(comparison["expected_incremental_net"]))
            chance=Decimal(str(comparison["probability_improves"]))
            if not delta.is_finite() or not chance.is_finite() or not 0<=chance<=1:
                return finish("invalid_hold_estimate",review=True)
            result.update(expected_incremental_net=str(delta),probability_holding_better=str(chance))
            result["evidence_ids"].append(position["hold_profile_evidence_id"])
            if delta<=0:
                return sell("holding_has_no_positive_expected_increment")
            return finish("positive_expected_hold_increment","HOLD",quantity=held)
        # Admission applies to new FMP buys, not to sales or hold reviews.
        if trade_type=="fmp":
            if (not isinstance(admission,dict) or admission["verified"] is not True
                    or admission["instrument"]!=q.contract.instrument or admission["provenance"]!=provenance
                    or admission["quote_id"]!=q.evidence_id
                    or admission["session"]!=now.astimezone(ET).date().isoformat()
                    or admission["previous_session"]!=_previous_session(now.astimezone(ET).date()).isoformat()
                    or not label(admission["evidence_id"]) or _time(admission["available_at"])>now):
                return finish("unverified_fmp_admission")
            fl=admission["public_float"]
            prior=_decimal(admission["previous_close"])
            if (type(fl) is not int or not 0<fl<=1000000 or prior<=0
                    or q.ask>=4 or q.bid<prior*Decimal("1.20")):
                return finish("fmp_eligibility_failed")
            result["evidence_ids"].append(admission["evidence_id"])
        if entry_budget is None:
            return finish("unverified_entry_budget")
        budget=_decimal(entry_budget)
        quantity=costs.quantity
        exposure=q.ask*q.contract.multiplier*quantity+costs.total
        result.update(estimated_purchase_plus_costs=str(exposure),entry_budget=str(budget))
        if exposure>budget or min(q.ask_size,q.bid_size)<quantity:
            return finish("forecast_quantity_exceeds_budget_or_liquidity")
        if net<=0:
            return finish("observed_expected_net_nonpositive")
        result["entry_limit"]=str(q.ask)
        return finish("positive_expected_net_entry","BUY",quantity=quantity)
    except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation,OverflowError):
        return finish("incomplete_or_inconsistent_evidence",review=held is None or bool(held))



def decide_from_forecasts(reference,forecasts,*,as_of,provenance,scope_id,
                          costs,max_gap,exit_cutoff,context,contextual_exit=None):
    """Route a fresh learner observation into Joe; do not select on outcomes.

    Context is a trusted, read-only adapter's independently verified position,
    selected frozen rule and entry/overnight/admission evidence. Forecasts
    must come from the current learning tick, never from the context adapter.
    Exact profile and reference matching prevents using an attractive but
    inapplicable forecast, or a stale checkpoint from a previous observation.
    """
    def unavailable(reason):
        return dict(status=reason,reference_id=reference.evidence_id,
                    review_required=True,decision=None,
                    actual_fills=False,order_authorized=False)
    if not isinstance(reference,VerifiedQuote):
        raise ValueError("Expected verified current observation")
    if context is None:
        return unavailable("decision_context_missing")
    if (not isinstance(context,dict)
            or not {"trade_type","position","rule"}<=context.keys()
            or context.keys()-{"trade_type","position","rule","entry_budget",
                               "admission","overnight_authorization_id","context_evidence","trade_state"}
            or context["trade_type"] not in TYPES):
        return unavailable("decision_context_invalid")
    rule=context["rule"]
    profile=rule.get("profile") if isinstance(rule,dict) else None
    matching={}
    if isinstance(profile,dict):
        for f in forecasts:
            if (isinstance(f,dict) and f.get("profile")==profile
                    and f.get("reference")==reference.record()
                    and isinstance(f.get("forecast_id"),str) and f["forecast_id"]):
                fid=f["forecast_id"]
                if fid in matching and matching[fid]!=f:
                    return unavailable("conflicting_forecast_identity")
                matching[fid]=f
    # Never choose by the size or sign of the predicted return. Ambiguous
    # profile matches receive no forecast, but still evaluate required exits.
    chosen=next(iter(matching.values())) if len(matching)==1 else None
    d=decide(context["trade_type"],[reference],as_of=as_of,provenance=provenance,
             scope_id=scope_id,costs=costs,max_gap=max_gap,exit_cutoff=exit_cutoff,
             position=context["position"],rule=rule,forecast=chosen,
             entry_budget=context.get("entry_budget"),admission=context.get("admission"),
             overnight_authorization_id=context.get("overnight_authorization_id"),
             contextual_exit=contextual_exit,trade_state=context.get("trade_state"),
             trade_state_required="trade_state" in context)
    return dict(status=("ambiguous_forecast" if len(matching)>1 else
                        "decision_recorded" if chosen is not None or d["reason"]=="selected_contextual_exit_matched" else "no_matching_forecast"),
                reference_id=reference.evidence_id,matching_forecasts=len(matching),
                matched_forecast_id=chosen["forecast_id"] if chosen is not None else None,
                review_required=d["review_required"] or len(matching)>1,decision=d,
                **({"context_evidence":context["context_evidence"]}
                   if isinstance(context.get("context_evidence"),dict) else {}),
                actual_fills=False,order_authorized=False)


def expected_duration(record):
    """Optional positive finite duration from the matched forecast cohort."""
    try:
        value=Decimal(str(record.get("expected_holding_seconds")))
        return value if value.is_finite() and value>0 else None
    except (InvalidOperation,ValueError,TypeError,AttributeError):
        return None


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
        rank_key=lambda d:(Decimal(d["probability_net_profit"]),Decimal(d["expected_net"]))
        best=max(map(rank_key,eligible))
        tied=[d for d in eligible if rank_key(d)==best]
        if len(tied)==1:
            return tied[0]
        durations=[expected_duration(d) for d in tied]
        if all(v is not None for v in durations):
            shortest=min(durations)
            winners=[d for d,v in zip(tied,durations) if v==shortest]
            if len(winners)==1:
                return winners[0]
    result=dict(version=VERSION,trade_type=first["trade_type"],as_of=first["as_of"],
                provenance=first["provenance"],paper_only=True,order_authorized=False,
                actual_fills=False,action="NO TRADE",quantity=None,instrument=None,
                reason="candidate_ranking_unverified" if len(eligible)>1 else "no_independent_entry_selected",
                expected_net=None,probability_net_profit=None,
                review_required=any(d["review_required"] for d in decisions),
                candidate_ids=[d["decision_id"] for d in decisions])
    result["decision_id"]=_id(result)
    return result
