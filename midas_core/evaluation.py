"""Traceable evaluation records, combination statistics, costs and retention."""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from itertools import combinations

RECORD_TYPES = {
    "input", "rejection", "output", "decision", "risk_decision",
    "validation", "execution", "market_outcome", "cost",
}


def direction_success(prediction, start, end):
    """Grade the endpoint move using the tolerance recorded with the forecast."""
    direction = prediction["direction"]
    if direction in {"unclear", "no prediction"}:
        return None
    band = prediction.get("steady_band_percent")
    if band is None and direction == "hold steady":
        return None
    tolerance = Decimal(str(band if band is not None else 0))
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("Invalid steady band percent")
    initial, final = Decimal(str(start)), Decimal(str(end))
    if not all(value.is_finite() and value > 0 for value in (initial, final)):
        raise ValueError("Prediction prices must be finite and positive")
    delta = (final - initial) * 100
    limit = initial * tolerance
    observed = "up" if delta > limit else "down" if delta < -limit else "hold steady"
    return direction == observed


def _time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate_records(records):
    """Validate IDs, lineage and the no-lookahead rule."""
    ids = set()
    for record in records:
        required = {"id", "agent", "type", "timestamp", "rules_version", "input_ids"}
        if not required.issubset(record):
            raise ValueError("evaluation record is incomplete")
        if record["id"] in ids:
            raise ValueError("evaluation record IDs must be unique")
        if record["type"] not in RECORD_TYPES:
            raise ValueError("unknown evaluation record type")
        _time(record["timestamp"])
        ids.add(record["id"])
    by_id = {record["id"]: record for record in records}
    modes = {record.get("mode") for record in records if record.get("mode")}
    if len(modes) > 1:
        raise ValueError("paper and live evaluation records cannot be mixed")
    for record in records:
        missing = set(record["input_ids"]) - ids
        if missing:
            raise ValueError("evaluation record references unknown inputs")
        if any(_time(by_id[parent]["timestamp"]) >
               _time(record["timestamp"]) for parent in record["input_ids"]):
            raise ValueError("lookahead lineage is forbidden")
        if record["id"] in record["input_ids"]:
            raise ValueError("evaluation record cannot reference itself")
    visiting, visited = set(), set()
    def visit(record_id):
        if record_id in visiting:
            raise ValueError("evaluation lineage cannot contain a cycle")
        if record_id in visited:
            return
        visiting.add(record_id)
        for parent in by_id[record_id]["input_ids"]:
            visit(parent)
        visiting.remove(record_id); visited.add(record_id)
    for record_id in by_id:
        visit(record_id)
    return True


def total_actual_cost(cost_records):
    """Unknown costs are pending and never silently treated as zero."""
    total, pending = 0.0, []
    for item in cost_records:
        if item.get("actual_amount") is None:
            pending.append(item["id"])
        else:
            value = float(item["actual_amount"])
            if value < 0:
                raise ValueError("cost cannot be negative")
            total += value
    return round(total, 2), pending


def observed_combinations(signal_ids, max_size=3):
    """Return observed singles/pairs/triples; never brute-force absent signals."""
    unique = sorted(set(signal_ids))
    result = []
    for size in range(1, min(max_size, len(unique)) + 1):
        result.extend(combinations(unique, size))
    return [list(item) for item in result]


def contribution_summary(observations, max_size=3):
    """Report association and controlled lift without claiming additive attribution.

    The same outcome may appear in several observed combinations. Consequently
    associated totals are deliberately labelled non-additive. Conditional lift
    compares rows containing a combination with rows not containing it; it is
    only reported when both groups exist and is still not causal attribution.
    """
    totals = defaultdict(lambda: {"observations": 0, "true_net": 0.0, "profitable": 0})
    for item in observations:
        net = float(item["true_net"])
        for combo in observed_combinations(item.get("signal_ids", []), max_size):
            key = tuple(combo)
            totals[key]["observations"] += 1
            totals[key]["true_net"] += net
            totals[key]["profitable"] += net > 0
    rows = []
    for combo, values in sorted(totals.items()):
        count = values["observations"]
        comparison = [float(x["true_net"]) for x in observations
                      if not set(combo).issubset(set(x.get("signal_ids", [])))]
        observed_average = values["true_net"] / count
        comparison_average = sum(comparison) / len(comparison) if comparison else None
        rows.append({
            "signal_ids": list(combo),
            "observations": count,
            "profitable_rate": round(values["profitable"] / count, 4),
            "associated_total_true_net_non_additive": round(values["true_net"], 2),
            "associated_average_true_net": round(observed_average, 2),
            "comparison_observations": len(comparison),
            "comparison_average_true_net": round(comparison_average, 2) if comparison_average is not None else None,
            "conditional_lift": round(observed_average-comparison_average, 2) if comparison_average is not None else None,
            "causal_contribution": None,
            "warning": "Association totals overlap and must not be added.",
        })
    return rows


def retention_action(record, now, active_evidence_ids=()):
    """Monitor relevance and return keep, summarize, or delete."""
    if record["id"] in set(active_evidence_ids):
        return "keep"
    if record.get("open_dependency") or not record.get("evaluation_complete"):
        return "keep"
    expires_at = record.get("expires_at")
    if not expires_at or _time(expires_at) > _time(now):
        return "keep"
    return "summarize" if record.get("learned_value") else "delete"


def retention_plan(records, now, active_evidence_ids=()):
    """Produce an auditable cleanup plan; deletion remains an explicit caller action."""
    active = set(active_evidence_ids)
    # Preserve every ancestor of evidence that is still active.
    by_id = {row["id"]: row for row in records}
    stack = list(active)
    while stack:
        current = stack.pop()
        for parent in by_id.get(current, {}).get("input_ids", []):
            if parent not in active:
                active.add(parent); stack.append(parent)
    plan = []
    for record in records:
        plan.append({"id": record["id"],
                     "action": retention_action(record, now, active),
                     "protected_by_lineage": record["id"] in active})
    return plan

