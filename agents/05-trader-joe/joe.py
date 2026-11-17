"""Trader Joe decision-record skeleton. Paper only; no broker access."""

ACTIONS = {"enter", "hold", "exit", "reverse", "do_nothing"}


def record_decision(decision_id, timestamp, action, reason, rules_version,
                    carnac_prediction_ids=(), jones_observation_ids=()):
    if action not in ACTIONS:
        raise ValueError("unknown Joe action")
    inputs = list(carnac_prediction_ids) + list(jones_observation_ids)
    if action != "do_nothing" and not inputs:
        raise ValueError("an actionable decision requires recorded inputs")
    return {
        "id": decision_id, "agent": "Trader Joe", "type": "decision",
        "timestamp": timestamp, "rules_version": rules_version,
        "input_ids": inputs, "action": action, "reason": reason,
        "paper_only": True,
    }

