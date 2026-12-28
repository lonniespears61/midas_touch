"""Ben decision review: actual outcomes and precommitted counterfactuals remain separate."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from collections import Counter

ACTIONS = {"enter", "exit", "hold", "reverse", "do_nothing"}
PROVENANCE = {"paper_sandbox", "synthetic"}

def clock(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Timestamp must have an offset")
    return dt

def amount(value, *, positive=False):
    if isinstance(value, bool):
        raise ValueError("Invalid monetary amount")
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid monetary amount") from exc
    if not n.is_finite() or (positive and n <= 0):
        raise ValueError("Invalid monetary amount")
    return n

def hypothetical(decision, evidence, provenance, as_of):
    """Evaluate a frozen long-option alternative, not an actual broker fill.

    Evidence must be prepared before the decision, with a predetermined exit
    deadline. The caller independently verifies quote coverage and feasibility.
    No alternative is inferred from hindsight or underlying direction alone.
    """
    if evidence is None:
        return {"status": "unknown", "net": None, "reason": "no frozen alternative"}
    at = clock(decision["timestamp"])
    if evidence.get("decision_id") != decision["id"] or evidence.get("provenance") != provenance:
        raise ValueError("Counterfactual lineage mismatch")
    if not clock(evidence["registered_at"]) <= at < clock(evidence["exit_due_at"]):
        raise ValueError("Counterfactual must be frozen before the outcome")
    due = clock(evidence["exit_due_at"])
    if as_of < due:
        return {"status": "pending", "net": None, "reason": "exit horizon incomplete"}
    if evidence.get("coverage_verified") is not True or evidence.get("feasible_at_decision") is not True:
        return {"status": "unknown", "net": None, "reason": "coverage or feasibility unverified"}
    try:
        a, b = evidence["entry_quote"], evidence["exit_quote"]
        for quote, boundary in ((a, at), (b, due)):
            if (quote["contract"] != evidence["contract"] or quote["provenance"] != provenance
                    or quote.get("freshness_verified") is not True
                    or type(quote.get("delay_minutes")) is not int or quote["delay_minutes"] != 0
                    or not 0 <= (boundary-clock(quote["observed_at"])).total_seconds() <= 60
                    or not clock(quote["observed_at"]) <= clock(quote["received_at"]) <= boundary):
                raise ValueError("Unverified boundary quote")
            if not quote.get("id") or amount(quote["bid"], positive=True) > amount(quote["ask"], positive=True):
                raise ValueError("Invalid quote")
        if a["id"] == b["id"]:
            raise ValueError("Repeated quote")
        q = evidence["quantity"]
        if type(q) is not int or q <= 0:
            raise ValueError("Invalid quantity")
        costs = amount(evidence["estimated_total_costs"])
        if costs < 0 or evidence.get("cost_model_frozen") is not True:
            raise ValueError("Missing frozen cost model")
        net = (amount(b["bid"]) - amount(a["ask"])) * q * 100 - costs
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"status": "unknown", "net": None, "reason": "incomplete verified price or cost evidence"}
    return {"status": "evaluated", "net": str(net), "quote_ids": [a["id"], b["id"]],
            "classification": "positive" if net > 0 else "nonpositive",
            "reason": "hypothetical bid/ask outcome, not broker execution"}

def review(decisions, *, provenance, as_of, trade_review=None, rejections=(), alternatives=()):
    """Return one review per decision; never infer missed trades from SPY direction."""
    if provenance not in PROVENANCE:
        raise ValueError("Explicit provenance required")
    now = clock(as_of)
    by_id = {}
    for d in decisions:
        if (not isinstance(d.get("id"), str) or not d["id"] or d["id"] in by_id
                or d.get("paper_only") is not True or d.get("action") not in ACTIONS
                or not d.get("reason") or not d.get("rules_version") or clock(d["timestamp"]) > now):
            raise ValueError("Invalid or duplicate Joe decision")
        by_id[d["id"]] = d
    def index(rows):
        result = {}
        for row in rows:
            key = row["decision_id"]
            if key not in by_id or key in result:
                raise ValueError("Unknown or duplicate decision evidence")
            result[key] = row
        return result
    blocked, counter = index(rejections), index(alternatives)
    for key, row in blocked.items():
        if (row.get("stage") not in {"Warren", "Felix", "Barry", "supervisor"}
                or not row.get("evidence_id") or not row.get("reason")
                or not clock(by_id[key]["timestamp"]) <= clock(row["timestamp"]) <= now):
            raise ValueError("Invalid rejection evidence")
    actual = {}
    if trade_review is not None:
        expected = "Webull PaperTrade" if provenance == "paper_sandbox" else "synthetic"
        if trade_review.get("provenance") != expected:
            raise ValueError("Mixed performance provenance")
        if trade_review.get("status") == "final":
            for t in trade_review["trades"]:
                if clock(t["exit_at"]) > now:
                    raise ValueError("Future trade result")
                for key in set(t["decision_ids"]):
                    if key in by_id:
                        actual.setdefault(key, []).append(t)
    results = []
    for key, d in by_id.items():
        linked = actual.get(key, [])
        rejection = blocked.get(key)
        if linked and rejection:
            raise ValueError("Conflicting terminal decision evidence")
        hypo = hypothetical(d, counter.get(key), provenance, now)
        outcome = "unresolved"
        if linked:
            outcome = "executed"
        elif rejection:
            outcome = "rejected"
        elif d["action"] == "do_nothing":
            outcome = "abstained"
        elif d["action"] == "hold":
            outcome = "held"
        opportunity = "unknown"
        if outcome in {"abstained", "rejected"} and hypo["status"] == "evaluated":
            opportunity = ("hypothetical_positive_rejected" if rejection else "hypothetical_missed_opportunity") if amount(hypo["net"]) > 0 else "no_positive_frozen_alternative"
        results.append({"decision_id": key, "action": d["action"], "reason": d["reason"],
                        "timestamp": d["timestamp"], "rules_version": d["rules_version"],
                        "input_ids": list(d.get("input_ids", [])), "status": outcome,
                        "trade_ids": [t["trade_id"] for t in linked],
                        "trade_outcomes": [t["outcome"] for t in linked],
                        "rejection": rejection, "hypothetical": hypo, "opportunity": opportunity})
    return {"provenance": provenance, "decisions": results, "counts": dict(Counter(r["status"] for r in results)),
            "opportunities": dict(Counter(r["opportunity"] for r in results)),
            "rule_changes_applied": False,
            "note": "Hypothetical outcomes are not actual P&L; rejected risk decisions are not policy failures."}
