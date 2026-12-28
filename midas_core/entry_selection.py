"""Compare independently supported entry alternatives through existing Joe.

Research/observation only. Each candidate has its own already frozen rule,
exact quantity/cost forecast and independently verified account context
from VerifiedDecisionContext. No new sizing formula, extrapolation, broker
call, risk authority or simultaneous allocation. Reconcile again after a
confirmed action before comparing another batch.
"""
from decimal import Decimal,InvalidOperation

from midas_core.initial_decisions import decide_from_forecasts,expected_duration
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc
from midas_core.trade_opportunity import CostEstimate,VerifiedQuote,_id

VERSION="entry-alternative-comparison.v2"
MAX_ALTERNATIVES=128


def _money(value):
    d=Decimal(str(value))
    if not d.is_finite():
        raise ValueError("Nonfinite monetary estimate")
    return d


def _label(value):
    return isinstance(value,str) and bool(value.strip())


def _screen(d,audit):
    """Require the existing exact candidate Warren/funds screen, not equity alone."""
    if not isinstance(audit,dict):
        return False
    try:
        needed=_money(d["estimated_purchase_plus_costs"])
        return (audit["status"]=="account_verified"
                and audit["budget_status"]=="candidate_funded_and_risk_screened"
                and audit["risk_screen_approved"] is True
                and _label(audit["snapshot_id"])
                and audit["snapshot_id"]==d["position_review_id"]
                and _label(audit["mode_evidence_id"])
                and _label(audit["funds_evidence_id"])
                and type(audit["proposed_quantity"]) is int
                and audit["proposed_quantity"]==d["quantity"]
                and needed>0
                and _money(audit["proposed_purchase_plus_costs"])==needed
                and _money(audit["available_funds"])>=needed
                and _money(audit["equity"])>0
                and _money(audit["committed"])>=0
                and _money(audit["daily_realized_pnl"]).is_finite()
                and _money(d["entry_budget"])>=needed)
    except (KeyError,TypeError,ValueError,InvalidOperation):
        return False


def _basis(d):
    """Compare USD net expectancy over a common decision/outcome basis.

    Different size, instrument, pattern or observed context may have
    different conditional estimates. They are alternatives, not pooled
    samples. Require the same estimation method/window, session, outcome
    deadline, cost-model version and news comparison method. The current
    multi-session interface has no common terminal deadline, so restrict
    such comparisons to sizes of the same exact candidate/profile.
    """
    p=d["comparison_profile"]
    costs=p["costs"]
    if (not _label(p.get("version")) or type(p.get("window")) is not int
            or p["window"]<1 or not _label(costs.get("version"))):
        return None
    common=dict(version=p["version"],feed=p["feed"],session_kind=p["session_kind"],
                window=p["window"],minimum=p["minimum"],
                comparison=p["comparison"],news_scope=p.get("news_scope"),
                cost_version=costs["version"],gap_seconds=p.get("gap_seconds"),
                cutoff_offset_seconds=p.get("cutoff_offset_seconds"),
                exit_cutoff=d["exit_cutoff"],holding_scope=p.get("holding_scope","same_session"))
    if d["exit_cutoff"] is None or common["holding_scope"]!="same_session":
        common.update(instrument=d["instrument"],trade_type=d["trade_type"],
                      exact_profile={k:v for k,v in p.items() if k!="costs"})
    return common


def compare_entry_alternatives(candidates,*,as_of,provenance):
    """Evaluate and rank a bounded set of exact, predeclared alternatives.

    Candidate fields: reference, forecasts, context, costs, scope_id,
    max_gap, exit_cutoff, optional contextual_exit. Context comes from the
    existing verified adapter for the particular candidate, not from the
    forecast. All alternatives use one current decision clock and one
    reconciled account snapshot. For a held position, keep its independent
    HOLD/SELL/review decision separate from competing new purchases.

    Current comparable modeled probability of net profit is primary; net
    dollars are secondary. When all probability/net tied candidates have
    supported durations, prefer the shortest. Otherwise retain the existing
    lower-commitment tie break. Report equal remaining ties as
    unresolved. No estimate is multiplied by a proposed size, and no
    unsupported size is synthesized. This selects at most one next entry
    recommendation, not a portfolio or permission to place an order.
    """
    now=utc(as_of)
    if (provenance not in ("synthetic","forward_observation")
            or not isinstance(candidates,(list,tuple))
            or not 1<=len(candidates)<=MAX_ALTERNATIVES):
        raise ValueError("Explicit bounded candidate set and provenance required")
    required={"reference","forecasts","context","costs","scope_id","max_gap","exit_cutoff"}
    rows=[]
    seen={}
    for c in candidates:
        if (not isinstance(c,dict) or not required<=c.keys()
                or c.keys()-required-{"contextual_exit"}
                or not isinstance(c["reference"],VerifiedQuote)
                or not isinstance(c["costs"],CostEstimate)
                or not isinstance(c["forecasts"],(list,tuple))
                or len(c["forecasts"])>MAX_ALTERNATIVES):
            raise ValueError("Explicit current forecast alternatives required")
        q=c["reference"]
        route=decide_from_forecasts(q,c["forecasts"],as_of=now,provenance=provenance,
                  scope_id=c["scope_id"],costs=c["costs"],max_gap=c["max_gap"],
                  exit_cutoff=c["exit_cutoff"],context=c["context"],
                  contextual_exit=c.get("contextual_exit"))
        d=route["decision"]
        ctx=c["context"]
        rule=ctx.get("rule") if isinstance(ctx,dict) else None
        pos=ctx.get("position") if isinstance(ctx,dict) else None
        key=_id([q.evidence_id,c["costs"].record(),rule,c["scope_id"]])
        row=dict(candidate_id=key,reference_id=q.evidence_id,
                 instrument=q.contract.instrument,quantity=c["costs"].quantity,
                 holding_review=isinstance(pos,dict) and type(pos.get("quantity")) is int
                         and pos["quantity"]>0,
                 evaluation=route,eligible=False)
        if d and d["action"]=="BUY":
            if not _screen(d,route.get("context_evidence")):
                row["reason"]="candidate_funds_or_risk_screen_unverified"
            else:
                row.update(eligible=True,reason="eligible",
                           expected_net=d["expected_net"],
                           probability_net_profit=d["probability_net_profit"],
                           expected_holding_seconds=d.get("expected_holding_seconds"),
                           committed_amount=d["estimated_purchase_plus_costs"],
                           comparison_basis=_basis(d))
        else:
            row["reason"]=d["reason"] if d else route["status"]
        if key in seen:
            if seen[key]!=row:
                raise ValueError("Conflicting duplicate alternative")
            continue
        seen[key]=row
        rows.append(row)
    rows.sort(key=lambda r:r["candidate_id"])
    eligible=[r for r in rows if r["eligible"]]
    reviews=[r for r in rows if r["holding_review"] or r["evaluation"]["review_required"]]
    # A snapshot is an account-wide identity, not a symbol-specific guess.
    # Do not aggregate independent decisions based on different bank states.
    snapshots={r["evaluation"]["decision"]["position_review_id"]
               for r in rows if r["evaluation"]["decision"] is not None
               and r["evaluation"]["decision"]["position_review_id"] is not None}
    funds={(_money(r["evaluation"]["context_evidence"]["available_funds"]),
            _money(r["evaluation"]["context_evidence"]["equity"]),
            _money(r["evaluation"]["context_evidence"]["committed"]),
            _money(r["evaluation"]["context_evidence"]["daily_realized_pnl"]))
           for r in eligible}
    ranked=[]
    selected=None
    if not eligible:
        status="no_supported_funded_entry"
    elif len(snapshots)!=1 or len(funds)!=1:
        status="account_comparison_unverified"
    elif len(eligible)>1 and (eligible[0]["comparison_basis"] is None
            or any(r["comparison_basis"]!=eligible[0]["comparison_basis"] for r in eligible)):
        status="incomparable_outcome_basis"
    else:
        def primary(r):
            return (-_money(r["probability_net_profit"]),-_money(r["expected_net"]))
        groups={}
        for row in eligible:
            groups.setdefault(primary(row),[]).append(row)
        duration_supported={key:all(expected_duration(r) is not None for r in group)
                            for key,group in groups.items()}
        def rank(r):
            key=primary(r)
            duration=expected_duration(r) if duration_supported[key] else Decimal(0)
            return (*key,duration,_money(r["committed_amount"]))
        ranked=sorted(eligible,key=lambda r:(rank(r),r["candidate_id"]))
        if any(r["evaluation"]["review_required"] or
               (r["evaluation"]["decision"] or {}).get("action")=="SELL" for r in reviews):
            status="independent_position_review_first"
        elif len(ranked)>1 and rank(ranked[0])==rank(ranked[1]):
            status="equal_net_and_exposure"
        else:
            status="next_entry_selected"
            selected=ranked[0]["evaluation"]["decision"]
    result=dict(version=VERSION,as_of=_iso(now),provenance=provenance,status=status,
                candidates=rows,ranked_candidate_ids=[r["candidate_id"] for r in ranked],
                holding_and_exception_review_ids=[r["candidate_id"] for r in reviews],
                selected=selected,actual_fills=False,order_authorized=False,
                exhaustive=False,method_selected=False)
    result["comparison_id"]=_id(result)
    return result
