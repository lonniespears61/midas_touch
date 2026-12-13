"""Newsboy daily report using all five Ben systems; no broker or transport calls."""
from collections import Counter
from decimal import Decimal
from midas_core.ben_decision_review import amount, clock
from midas_core.ben_learning import learn
from midas_core.ben_rule_suggestions import suggest
from midas_core.session_calendar import ET

TARGET = Decimal("10.00")

def build(day, sessions, *, provenance, as_of, operational=None):
    """Compose a private daily report from verified Ben review outputs.

    Each session contains day, prediction_grades, decision_review, trade_review.
    Missing financial evidence is never equivalent to zero trading profit.
    Operational evidence is optional and may only contain aggregate counters
    and a boolean stop status, never account or credential data.
    """
    now = clock(as_of)
    if day != now.astimezone(ET).date().isoformat():
        raise ValueError("Report day must match exchange date")
    if any(s["day"] > day for s in sessions):
        raise ValueError("Future session in report")
    learning = learn(sessions, provenance=provenance, as_of=as_of)
    proposals = suggest(learning)
    current = next((s for s in sessions if s["day"] == day), {})
    predictions = Counter(p["direction_outcome"] for p in current.get("prediction_grades", []))
    scored = predictions["successful"] + predictions["unsuccessful"]
    decision = current.get("decision_review")
    decisions = Counter(d["status"] for d in (decision or {}).get("decisions", []))
    opportunities = Counter(d["opportunity"] for d in (decision or {}).get("decisions", []))
    trade = current.get("trade_review")
    label = "TEST ONLY / SYNTHETIC" if provenance == "synthetic" else "WEBULL PAPER"
    lines = [f"MIDAS NEWSBOY | {label} | {day}"]
    if trade and trade["status"] == "final":
        daily = trade["daily"]
        if daily.get("status") != "final" or daily.get("provenance") != trade["provenance"] or daily.get("session") != day:
            raise ValueError("Inconsistent daily settlement")
        net = amount(daily["true_net_profit"])
        gross = amount(daily["gross_realized_pnl"])
        fees = amount(daily["actual_order_costs"])
        total_costs = gross - net
        if fees < 0 or total_costs < fees - Decimal(".01"):
            raise ValueError("Inconsistent costs")
        lines += [f"Closed trades {len(trade['trades'])}: {trade['wins']} wins, {trade['losses']} losses, {trade['breakeven']} flat.",
                  f"USD gross {gross:.2f}; order fees {fees:.2f}; operating costs {total_costs-fees:.2f}; net {net:.2f}.",
                  f"Daily net target {TARGET:.2f}; difference {net-TARGET:+.2f}; {'met' if net >= TARGET else 'not met'}."]
        if not trade["trades"]:
            lines.append("Verified no closed trades; daily operating costs still apply.")
        for i, t in enumerate(trade["trades"], 1):
            lines.append(f"Trade {i}: {t['entry_at']} to {t['exit_at']}; {t['outcome']}; net before operating costs USD {amount(t['net_before_operating_costs']):.2f}.")
    else:
        lines += ["Closed trades, wins, losses and net P&L unverified; reconciliation pending.",
                  "Daily USD 10.00 net target: not assessable."]
    accuracy = f"{predictions['successful']}/{scored} ({predictions['successful']/scored:.1%})" if scored else "unavailable"
    lines += [f"15-minute SPY diagnostic: {accuracy}; pending {predictions['pending']}; no prediction {predictions['no prediction']}; other unscored {sum(predictions.values())-scored-predictions['pending']-predictions['no prediction']}.",
              f"Decisions {sum(decisions.values())}: executed {decisions['executed']}; abstained {decisions['abstained']}; rejected {decisions['rejected']}; held {decisions['held']}; unresolved {decisions['unresolved']}.",
              f"Hypothetical missed opportunities {opportunities['hypothetical_missed_opportunity']}; positive rejected alternatives {opportunities['hypothetical_positive_rejected']}; unknown {opportunities['unknown']}. Not actual profit."]
    if not current:
        lines.append("No session evidence available; not a verified idle day.")
    elif decision is None:
        lines.append("Decision review unavailable; zero recorded decisions does not establish zero activity.")
    operational = operational or {}
    for key, text in (("anomalies", "Anomalies"), ("unresolved_orders", "Unresolved orders"), ("position_gaps", "Position monitoring gaps"), ("feed_errors", "Feed errors")):
        value = operational.get(key)
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Invalid operational count")
        lines.append(f"{text}: {value if value is not None else 'unverified'}.")
    stopped = operational.get("stopped")
    if stopped is not None and type(stopped) is not bool:
        raise ValueError("Invalid stop status")
    lines.append("Trading stop: " + ("latched" if stopped is True else "not latched" if stopped is False else "unverified") + ".")
    lines.append(f"Lessons: {len(learning['sessions'])} session(s) reviewed; {len(learning['patterns'])} recurring research leads.")
    if not learning["patterns"]:
        lines.append("No recurring pattern established; collect more verified evidence.")
    for p in learning["patterns"]:
        # Do not send raw internal evidence IDs or unrestricted decision reasons over Telegram.
        lines.append(f"Lesson: {p['kind']} / {p['outcome']}, {p['count']}/{p['group_total']} observations across {len(p['distinct_days'])} days.")
    lines.append("Rule suggestions (research only):")
    for p in proposals["suggestions"]:
        lines.append(f"- {p['research_question']} Evidence: {p['sample_count']}/{p['group_total']} observations across {len(p['distinct_days'])} days.")
    if not proposals["suggestions"]:
        lines.append("None supported yet.")
    lines.append("Rule changes applied: none. Independent validation and authorization required.")
    return {"day": day, "provenance": provenance, "report": "\n".join(lines),
            "learning": learning, "suggestions": proposals, "financial_status": "final" if trade and trade["status"] == "final" else "provisional"}
