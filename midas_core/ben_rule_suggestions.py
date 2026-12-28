"""Ben's research proposals: evidence-backed, never executable trading rules."""
import hashlib
import json
from datetime import date
from midas_core.ben_decision_review import amount

# Fixed research questions, not new entry/exit thresholds or risk policies.
QUESTIONS = {
    ("prediction_diagnostic", "unsuccessful"): (
        "forecast_filter", "Test whether additional independent confirmation improves the forecast rule."),
    ("prediction_diagnostic", "successful"): (
        "forecast_robustness", "Test whether the observed forecast performance persists on unseen sessions."),
    ("trade_episode", "loss"): (
        "loss_attribution", "Investigate entry timing, exit timing, spread and fees using linked trade records."),
    ("trade_episode", "win"): (
        "profit_attribution", "Investigate which recorded entry and exit inputs distinguish profitable episodes."),
    ("hypothetical", "positive"): (
        "opportunity_review", "Test the frozen alternative on independent sessions; retain all existing risk gates."),
    ("hypothetical", "nonpositive"): (
        "abstention_review", "Test whether the existing abstention filter avoids nonpositive alternatives."),
    ("decision_status", "rejected"): (
        "rejection_review", "Investigate rejection causes and evidence quality without weakening any risk control."),
    ("decision_status", "unresolved"): (
        "lineage_review", "Investigate unresolved decision records before drawing performance conclusions."),
}

def suggest(learning):
    """Convert repeated observations into research-only proposals.

    A proposal is not a validated rule. Require a new independent frozen
    baseline/candidate comparison before any separately authorized change.
    """
    provenance = learning["provenance"]
    if provenance not in {"synthetic", "paper_sandbox"}:
        raise ValueError("Explicit provenance required")
    sessions = learning["sessions"]
    if len(set(sessions)) != len(sessions) or any(date.fromisoformat(d).isoformat()!=d for d in sessions):
        raise ValueError("Invalid session population")
    if learning.get("rule_changes_applied") is not False:
        raise ValueError("Unexpected rule activation")
    proposals, seen = [], set()
    for pattern in learning["patterns"]:
        key = (pattern["kind"], pattern["outcome"])
        if key not in QUESTIONS:
            continue
        ids = pattern["evidence_ids"]
        days = pattern["distinct_days"]
        count, denominator = pattern["count"], pattern["group_total"]
        if (pattern.get("status") != "research_lead"
                or type(count) is not int or type(denominator) is not int
                or not 2 <= count <= denominator or len(ids) != count
                or not all(isinstance(i, str) and i for i in ids)
                or len(set(ids)) != count or not 2 <= len(days) <= count
                or len(set(days)) != len(days) or not set(days).issubset(sessions)):
            raise ValueError("Insufficient or inconsistent pattern evidence")
        group = pattern["group"]
        if not isinstance(group, str) or not group:
            raise ValueError("Missing pattern group")
        signature = (*key, group)
        if signature in seen:
            raise ValueError("Duplicate research pattern")
        seen.add(signature)
        category, question = QUESTIONS[key]
        net = pattern.get("sum_net_before_overhead")
        if key[0] in {"trade_episode", "hypothetical"}:
            if net is None:
                raise ValueError("Missing financial evidence")
            net = str(amount(net))
        else:
            if net is not None:
                raise ValueError("Unexpected financial attribution")
        identity = json.dumps([provenance, list(signature), sorted(ids), sorted(days)], separators=(",", ":"))
        proposals.append({
            "change_id": "research/" + hashlib.sha256(identity.encode()).hexdigest()[:24],
            "category": category, "research_question": question,
            "pattern_group": group, "observed_outcome": key[1],
            "evidence_ids": sorted(ids), "distinct_days": sorted(days),
            "sample_count": count, "group_total": denominator,
            "observed_fraction": round(count/denominator, 4),
            "net_before_overhead": net,
            "financial_basis": "hypothetical" if key[0]=="hypothetical" else
                               ("realized_paper" if provenance=="paper_sandbox" else "synthetic")
                               if key[0]=="trade_episode" else "not_applicable",
            "status": "research_only", "activation_authorized": False,
            "validation_required": [
                "Freeze baseline, candidate, costs and independent evaluation sessions before access.",
                "Compare net profit including all costs, daily losses and drawdown on the same sessions.",
                "Preserve paper-only execution, capital limits, daily loss limit, anomaly holds and authorization.",
                "Require independent evidence and separate authorized activation; no automatic change."
            ]})
    return {"provenance": provenance, "suggestions": sorted(proposals, key=lambda p:p["change_id"]),
            "rule_changes_applied": False,
            "note": "Recurring evidence suggests questions, not proven improvements. No parameter or risk policy changes."}
