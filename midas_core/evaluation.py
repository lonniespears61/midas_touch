"""Traceable evaluation records, combination statistics, costs and retention."""

from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

RECORD_TYPES = {
    "input", "rejection", "output", "decision", "risk_decision",
    "validation", "execution", "market_outcome", "cost",
}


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
    for record in records:
        missing = set(record["input_ids"]) - ids
        if missing:
            raise ValueError("evaluation record references unknown inputs")
        if any(_time(next(r["timestamp"] for r in records if r["id"] == parent)) >
               _time(record["timestamp"]) for parent in record["input_ids"]):
            raise ValueError("lookahead lineage is forbidden")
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
    """Aggregate final true-net result for every observed signal combination."""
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
        rows.append({
            "signal_ids": list(combo),
            "observations": count,
            "profitable_rate": round(values["profitable"] / count, 4),
            "total_true_net": round(values["true_net"], 2),
            "average_true_net": round(values["true_net"] / count, 2),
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

