"""Ben: descriptive, evidence-linked learning across distinct completed sessions.

No rule activation, causal attribution, or mixing of actual and hypothetical P&L.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from midas_core.ben_decision_review import amount, clock


def learn(sessions, *, provenance, as_of):
    """Aggregate Ben's existing review outputs into reproducible research leads.

    Each session contains day, prediction_grades, decision_review and optionally
    trade_review. Repeated evidence IDs are rejected rather than counted twice.
    Prediction scores are diagnostic only; recurring observations are not
    independent statistical trials. A pattern is recurring on >=2 distinct days,
    an explicitly descriptive threshold, not a rule-change criterion.
    """
    if provenance not in {"paper_sandbox", "synthetic"}:
        raise ValueError("Explicit provenance required")
    now = clock(as_of)
    expected = "Webull PaperTrade" if provenance == "paper_sandbox" else "synthetic"
    days, seen = set(), set()
    groups = defaultdict(list)
    coverage = {"predictions_scored": 0, "predictions_unscored": 0,
                "decisions": 0, "actual_trades": 0, "hypothetical_evaluated": 0,
                "hypothetical_unknown": 0, "trade_sessions_unverified": 0}

    def add(kind, label, day, ident, outcome, net=None):
        groups[(kind, label)].append({"day": day, "evidence_id": ident,
                                      "outcome": outcome, "net": net})

    def unique(kind, ident):
        if not isinstance(ident, str) or not ident or (kind, ident) in seen:
            raise ValueError("Missing or duplicate learning evidence")
        seen.add((kind, ident))

    def in_day(stamp, day):
        from midas_core.session_calendar import ET
        dt = clock(stamp)
        if dt > now or dt.astimezone(ET).date().isoformat() != day:
            raise ValueError("Evidence outside session or in future")

    for session in sessions:
        day = session["day"]
        from midas_core.session_calendar import ET
        if date.fromisoformat(day).isoformat() != day or day > now.astimezone(ET).date().isoformat() or day in days:
            raise ValueError("Invalid or duplicate learning session")
        days.add(day)
        for p in session.get("prediction_grades", []):
            if p["provenance"] != provenance:
                raise ValueError("Mixed prediction provenance")
            in_day(p["predicted_at"], day)
            ident = p["prediction_id"] + "@" + clock(p["predicted_at"]).isoformat()
            unique("prediction", ident)
            outcome = p["direction_outcome"]
            if outcome not in {"successful", "unsuccessful", "pending", "no prediction", "not applicable", "invalidated"}:
                raise ValueError("Unknown prediction outcome")
            if outcome in {"successful", "unsuccessful"}:
                if clock(p["due_at"]) > now or len(set(p["quote_ids"])) != 2:
                    raise ValueError("Unverified prediction outcome")
                coverage["predictions_scored"] += 1
                add("prediction_diagnostic", p["rules_version"] + "|" + p["diagnostic"],
                    day, ident, outcome)
            else:
                coverage["predictions_unscored"] += 1
        decisions = session.get("decision_review")
        if decisions is not None:
            if decisions["provenance"] != provenance:
                raise ValueError("Mixed decision provenance")
            for d in decisions["decisions"]:
                ident = d["decision_id"]
                unique("decision", ident)
                in_day(d["timestamp"], day)
                coverage["decisions"] += 1
                label = d["rules_version"] + "|" + d["action"] + "|" + d["reason"]
                add("decision_status", label, day, ident, d["status"])
                h = d["hypothetical"]
                if h["status"] == "evaluated":
                    net = amount(h["net"])
                    coverage["hypothetical_evaluated"] += 1
                    add("hypothetical", label, day, ident,
                        "positive" if net > 0 else "nonpositive", net)
                else:
                    coverage["hypothetical_unknown"] += 1
        trades = session.get("trade_review")
        if trades is not None and trades["provenance"] != expected:
            raise ValueError("Mixed trade provenance")
        if trades is None or trades["status"] != "final":
            coverage["trade_sessions_unverified"] += 1
            continue
        if trades["session"] != day:
            raise ValueError("Trade session mismatch")
        for t in trades["trades"]:
            ident = t["trade_id"]
            unique("trade", ident)
            in_day(t["entry_at"], day)
            in_day(t["exit_at"], day)
            net = amount(t["net_before_operating_costs"])
            outcome = "win" if net > 0 else "loss" if net < 0 else "breakeven"
            if outcome != t["outcome"]:
                raise ValueError("Trade outcome mismatch")
            coverage["actual_trades"] += 1
            # One row per episode, even if multiple decisions link to it.
            add("trade_episode", "all contracts", day, ident, outcome, net)

    patterns = []
    for (kind, label), rows in sorted(groups.items()):
        outcomes = defaultdict(list)
        for row in rows:
            outcomes[row["outcome"]].append(row)
        for outcome, subset in sorted(outcomes.items()):
            distinct = sorted({r["day"] for r in subset})
            if len(distinct) < 2:
                continue
            values = [r["net"] for r in subset if r["net"] is not None]
            patterns.append({"kind": kind, "group": label, "outcome": outcome,
                "count": len(subset), "group_total": len(rows),
                "distinct_days": distinct, "evidence_ids": sorted(r["evidence_id"] for r in subset),
                "sum_net_before_overhead": str(sum(values, Decimal(0))) if values else None,
                "status": "research_lead", "action": "investigate and independently validate"})
    return {"provenance": provenance, "sessions": sorted(days), "coverage": coverage,
            "patterns": patterns, "rule_changes_applied": False,
            "note": "Repeated observations are descriptive, not causal or independent validation. Hypothetical and realized results are separate; trade totals exclude operating overhead."}


# Current prospective pattern ledger: keep the original immutable grade as
# the learning evidence, with separate links to observation-only decisions.
# Never feed the legacy fixed-horizon option counterfactual into this path.
def init_pattern_feedback(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS ben_pattern_decision_links(
            forecast_id TEXT NOT NULL REFERENCES pattern_forecasts(id) ON DELETE CASCADE,
            review_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY(forecast_id,review_id));
        CREATE INDEX IF NOT EXISTS ben_pattern_grade_clock
            ON pattern_grades(evaluated_at,forecast_id);
        CREATE INDEX IF NOT EXISTS ben_pattern_forecast_clock
            ON pattern_forecasts(recorded_at,id);
    """)


def link_pattern_decision(db, route, *, batch=None, candidate=None):
    """Record explicit current forecast lineage within the caller transaction.

    Candidate-only routes are linked only after the authoritative batch has
    completed inventory review. A recommendation is never a trade fill.
    """
    import json
    from midas_core.prospective_outcome_ledger import _json
    fid=route.get("matched_forecast_id")
    decision=route.get("decision")
    if fid is None or not isinstance(decision,dict):
        return
    if not db.in_transaction:
        raise RuntimeError("Decision feedback must commit with its source review")
    row=db.execute("SELECT payload FROM pattern_forecasts WHERE id=?",(fid,)).fetchone()
    if row is None:
        raise ValueError("Decision references unknown pattern forecast")
    forecast=json.loads(row[0])
    if (forecast["reference"]["evidence_id"]!=route["reference_id"]
            or clock(forecast["recorded_at"])>clock(decision["as_of"])
            or decision.get("forecast_id") not in (None,fid)
            or route["actual_fills"] is not False or route["order_authorized"] is not False
            or decision["actual_fills"] is not False or decision["order_authorized"] is not False):
        raise ValueError("Incompatible prospective decision feedback")
    action=decision["action"]
    if batch is None:
        review_id=decision["decision_id"]
        disposition="no_trade" if action=="NO TRADE" else "recommended"
        reason=decision["reason"]
    else:
        if candidate is None or batch["actual_fills"] is not False or batch["order_authorized"] is not False:
            raise ValueError("Expected observation-only final batch candidate")
        review_id=batch["comparison_id"]+":"+candidate["candidate_id"]
        selected=batch.get("selected")
        if selected is not None and selected["decision_id"]==decision["decision_id"]:
            disposition="selected"
        elif candidate["holding_review"]:
            disposition="holding_review"
        elif candidate["eligible"]:
            disposition="not_selected"
        elif action=="BUY":
            disposition="screened_out"
        else:
            disposition="no_trade" if action=="NO TRADE" else "position_review"
        reason=candidate["reason"]
    payload=dict(review_id=review_id,decision_id=decision["decision_id"],
                 as_of=decision["as_of"],action=action,disposition=disposition,
                 reason=reason,decision_reason=decision["reason"],
                 batch_status=batch["status"] if batch is not None else None,
                 actual_fills=False,order_authorized=False)
    encoded=_json(payload)
    previous=db.execute("SELECT payload FROM ben_pattern_decision_links WHERE forecast_id=? AND review_id=?",
                        (fid,review_id)).fetchone()
    if previous is not None:
        if previous[0]!=encoded:
            raise ValueError("Conflicting decision feedback")
        return
    db.execute("INSERT INTO ben_pattern_decision_links VALUES(?,?,?)",(fid,review_id,encoded))


def pattern_feedback(ledger, *, since, through, matured_only=False, after=None, limit=128):
    """Read a bounded, time-scoped review directly from Ben's existing grades.

    For a complete frozen review follow next_after until more is false.
    Repeated reads are not new observations or additional learning samples.
    Missing links mean no linked decision, not a proven missed opportunity.
    """
    import json
    from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso
    from midas_core.pythagoras import utc
    if not isinstance(ledger,ProspectiveLedger) or type(limit) is not int or not 1<=limit<=512:
        raise ValueError("Bounded existing-ledger review required")
    start,end=_iso(since),_iso(through)
    if start>end or utc(through)>utc(ledger.clock()):
        raise ValueError("Invalid review clock")
    if after is not None and (not isinstance(after,(list,tuple)) or len(after)!=2
            or not all(isinstance(x,str) for x in after) or not start<=after[0]<=end):
        raise ValueError("Invalid feedback continuation")
    db=ledger.db
    empty=dict(provenance=ledger.provenance,since=start,through=end,
               matured_only=matured_only,rows=[],more=False,next_after=None,
               actual_fills=False,order_authorized=False)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pattern_forecasts'").fetchone():
        return empty
    # Match the source's index and keep the stable time/ID ordering.
    timecol="g.evaluated_at" if matured_only else "f.recorded_at"
    join="JOIN" if matured_only else "LEFT JOIN"
    params=[end,start,end]
    where=""
    if after is not None:
        where=f" AND ({timecol},f.id)>(?,?)"
        params.extend(after)
    params.append(limit+1)
    rows=db.execute(f"""SELECT f.id,f.payload,g.payload,{timecol}
        FROM pattern_forecasts f {join} pattern_grades g
        ON g.forecast_id=f.id AND g.evaluated_at<=?
        WHERE {timecol} BETWEEN ? AND ?{where}
        ORDER BY {timecol},f.id LIMIT ?""",params).fetchall()
    linked=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ben_pattern_decision_links'").fetchone()
    output=[]
    for fid,encoded,graded,stamp in rows[:limit]:
        forecast=json.loads(encoded)
        grade=json.loads(graded) if graded else None
        decisions=[json.loads(p) for (p,) in db.execute(
            "SELECT payload FROM ben_pattern_decision_links WHERE forecast_id=? ORDER BY review_id",(fid,))] if linked else []
        decisions=[d for d in decisions if clock(d["as_of"])<=utc(through)]
        positive=grade is not None and grade["status"]=="resolved" and amount(grade["net"])>0
        dispositions={d["disposition"] for d in decisions}
        opportunity="not_assessed"
        if forecast["profile"]["stage"]=="entry" and grade is not None and grade["status"]=="resolved":
            if not decisions:
                opportunity="unlinked_prediction"
            elif dispositions & {"selected","recommended"}:
                opportunity="recommended_not_a_fill"
            elif dispositions & {"not_selected","no_trade","screened_out"}:
                opportunity="positive_unselected_model" if positive else "nonpositive_unselected_model"
        output.append(dict(forecast_id=fid,forecast=forecast,grade=grade,
                           outcome_status=grade["status"] if grade else "pending",
                           decisions=decisions,opportunity=opportunity,
                           financial_basis="modeled_quote_outcome",actual_fills=False))
    return dict(empty,rows=output,more=len(rows)>limit,
                next_after=[rows[limit-1][3],rows[limit-1][0]] if len(rows)>limit else None)


def matched_news_feedback(ledger, *, since, through, after=None, limit=128):
    """Read frozen matched market/news forecasts, not independent trade counts.

    A pair must share the episode, checkpoint, observed exit and net basis.
    Unscored and missing pairs are retained as explicit evidence gaps. No
    weighting or promotion is performed by this read-only review.
    """
    import json
    from decimal import Decimal
    from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
    from midas_core.pythagoras import utc
    if not isinstance(ledger,ProspectiveLedger) or type(limit) is not int or not 1<=limit<=512:
        raise ValueError("Bounded existing-ledger review required")
    start,end=_iso(since),_iso(through)
    if start>end or utc(through)>utc(ledger.clock()):
        raise ValueError("Invalid review clock")
    if after is not None and (not isinstance(after,(tuple,list)) or len(after)!=2
            or not all(isinstance(x,str) for x in after) or not start<=after[0]<=end):
        raise ValueError("Invalid review continuation")
    db=ledger.db
    result=dict(provenance=ledger.provenance,since=start,through=end,rows=[],
                more=False,next_after=None,actual_fills=False,order_authorized=False,
                method_selected=False)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pattern_forecasts' AND type='table'").fetchone():
        return result
    params=[start,end]
    seek=""
    if after is not None:
        seek=" AND (f.recorded_at,f.id)>(?,?)"
        params.extend(after)
    params.append(limit+1)
    baselines=db.execute("""SELECT f.id,f.episode_id,f.recorded_at,f.payload,f.session
        FROM pattern_forecasts f WHERE f.recorded_at BETWEEN ? AND ?
        AND json_extract(f.profile,'$.comparison')='matched_market'"""+seek+
        " ORDER BY f.recorded_at,f.id LIMIT ?",params).fetchall()
    for fid,episode,recorded,encoded,session in baselines[:limit]:
        base=json.loads(encoded)
        ctx=base.get("context",{}).get("news") or {}
        state=ctx.get("state")
        row=dict(baseline_id=fid,episode_id=episode,recorded_at=recorded,session=session,
                 news_state=state,scope=ctx.get("scope"),status="missing_pair",
                 conditioned_id=None,brier_improvement=None)
        result["rows"].append(row)
        if state not in ("event","covered_no_event") or ctx.get("scope")!=base["profile"].get("news_scope"):
            row["status"]="invalid_coverage"
            continue
        profile=dict(base["profile"],comparison="market_plus_news",news_state=state)
        match=db.execute("""SELECT id,payload,recorded_at,session FROM pattern_forecasts
            WHERE episode_id=? AND profile=?""",(episode,_json(profile))).fetchone()
        if match is None:
            continue
        nid,npayload,nrecorded,nsession=match
        news=json.loads(npayload)
        row["conditioned_id"]=nid
        if (recorded!=nrecorded or session!=nsession or base["recorded_at"]!=recorded
                or news["recorded_at"]!=recorded or base["reference"]!=news["reference"]
                or base["context"]!=news["context"] or base.get("exit_now_net")!=news.get("exit_now_net")
                or base.get("net_basis")!=news.get("net_basis")):
            row["status"]="checkpoint_mismatch"
            continue
        grades=[]
        for ident in (fid,nid):
            grade=db.execute("SELECT evaluated_at,payload FROM pattern_grades WHERE forecast_id=? AND evaluated_at<=?",
                             (ident,end)).fetchone()
            grades.append((grade[0],json.loads(grade[1])) if grade else None)
        if any(g is None for g in grades):
            row["status"]="pending"
            continue
        (bt,bg),(nt,ng)=grades
        if bt!=nt or bt<recorded or any(bg.get(k)!=ng.get(k) for k in
            ("status","exit","net","incremental_net","net_basis","holding_seconds")):
            row["status"]="outcome_mismatch"
            continue
        if bg["status"]!="resolved":
            row["status"]="unresolved"
            continue
        if bg.get("actual_fills") is not False or ng.get("actual_fills") is not False:
            row["status"]="invalid_provenance"
            continue
        if any(g.get("brier") is None for g in (bg,ng)):
            row["status"]="unscored"
            continue
        scores=[Decimal(g["brier"]) for g in (bg,ng)]
        if any(not v.is_finite() or not 0<=v<=2 for v in scores):
            row["status"]="invalid_score"
            continue
        row.update(status="paired_scored",baseline_brier=str(scores[0]),
                   conditioned_brier=str(scores[1]),brier_improvement=str(scores[0]-scores[1]),
                   modeled_net=bg["net"],evaluated_at=bt)
    result["more"]=len(baselines)>limit
    if result["more"]:
        last=baselines[limit-1]
        result["next_after"]=[last[2],last[0]]
    return result


def fmp_replay_feedback(state, *, day, trades, evaluations, abstentions=(), timing=None):
    """Advance offline gross-only feedback after a complete replay day.

    This namespace is separate from prospective grades and actual fills.
    Only completed simulated episodes contribute to gross win frequency.
    Unmatched oracle windows are descriptive, never assumed net wins.
    """
    import math
    from copy import deepcopy
    from datetime import date
    if date.fromisoformat(day).isoformat()!=day:
        raise ValueError("Invalid replay day")
    out=deepcopy(state)
    if out.get("through", "")>=day:
        raise ValueError("Nonchronological or duplicate FMP feedback")
    patterns=out.setdefault("patterns", {})
    seen=set()
    for trade in trades:
        ident=(trade["source_identity"],trade["signal_at_ns"])
        if ident in seen:
            raise ValueError("Duplicate simulated episode")
        seen.add(ident)
        if trade.get("net_return") is not None:
            raise ValueError("Unexpected net evidence in gross-only replay")
        p=patterns.setdefault(trade["pattern"],dict(n=0,wins=0,sum=0.0,days=[]))
        if trade["status"]!="closed":
            continue
        value=trade["gross_return"]
        if not math.isfinite(value):
            raise ValueError("Invalid gross outcome")
        p["n"]+=1
        p["wins"]+=value>0
        p["sum"]+=value
        if day not in p["days"]:
            p["days"].append(day)
    out["unmatched_windows"]=out.get("unmatched_windows",0)+sum(
        len(e["unmatched_hindsight_windows"]) for e in evaluations)
    # Signed counterfactual wave labels are not episode returns. Include
    # unfavorable and flat controls, not merely profitable oracle windows.
    cohort=out.setdefault("abstentions",{})
    for key, row in abstentions.items() if hasattr(abstentions,"items") else abstentions:
        if (row["n"]<=0 or not 0<=row["wins"]<=row["n"]
                or not math.isfinite(row["sum"])):
            raise ValueError("Invalid abstention evidence")
        p=cohort.setdefault(key,dict(n=0,wins=0,sum=0.0,days=[],identities=[]))
        for field in ("n","wins","sum"):
            p[field]+=row[field]
        if day not in p["days"]:p["days"].append(day)
        p["identities"]=list(dict.fromkeys(p["identities"]+row["identities"]))[:2]
    # Timing labels are signed counterfactuals, not realized episode P&L.
    for cohort, rows in (timing or {}).items():
        if cohort not in ("entry_timing", "hold_timing"):
            raise ValueError("Unknown timing cohort")
        dest=out.setdefault(cohort,{})
        for key,row in rows.items():
            if row["n"]<=0 or not 0<=row["wins"]<=row["n"] or not math.isfinite(row["sum"]):
                raise ValueError("Invalid timing evidence")
            p=dest.setdefault(key,dict(n=0,wins=0,sum=0.0,days=[],identities=[]))
            for field in ("n","wins","sum"):p[field]+=row[field]
            if day not in p["days"]:p["days"].append(day)
            p["identities"]=list(dict.fromkeys(p["identities"]+row["identities"]))[:2]
    out["through"]=day
    out["provenance"]="historical_ohlcv_hypothetical_gross"
    return out
