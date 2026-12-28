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
