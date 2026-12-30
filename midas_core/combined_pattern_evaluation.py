"""Offline, matched joint-pattern probability research. No discovery or orders."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import chain
from statistics import mean

from midas_core.probability_learning import estimate_counts, outcome_contribution
from midas_core.session_calendar import ET

MAX_ROWS = 20000
MAX_FEATURES = 6
DIRECTIONS = ("up", "down", "unchanged")


def _clock(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Offset-aware evidence clock required")
    return value.astimezone(timezone.utc)


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


@dataclass(frozen=True)
class Context:
    """Frozen categorical feature state and actual known-at clock.

    A missing state, late state, or missing observation is unknown, not false.
    Feature extraction, thresholds and versioning belong to the source adapter.
    """
    value: str
    known_at: datetime

    def __post_init__(self):
        if not _name(self.value):
            raise ValueError("Explicit nonempty state required")
        _clock(self.known_at)


@dataclass(frozen=True)
class Evidence:
    scope: str  # verified cohort/feed/price basis/session/definition identity
    instrument: str  # verified listing or exact contract
    occurrence_id: str
    reference_at: datetime
    decision_at: datetime
    target_at: datetime
    features: dict
    return_bp: str | None = None
    outcome_available_at: datetime | None = None


def _state(row, ids):
    values = []
    for feature in ids:
        ctx = row.features.get(feature)
        if ctx is None or _clock(ctx.known_at) > _clock(row.decision_at):
            return None
        values.append(ctx.value)
    return tuple(values)


def _specs(ids):
    # Baseline, each single, each leave-one-out comparator, full joint.
    # Deduplicate identical subsets; do not search all feature combinations.
    return tuple(dict.fromkeys(chain(
        [()], ((x,) for x in ids),
        (tuple(x for x in ids if x != omitted) for omitted in ids), [ids])))


def _label(spec):
    return "baseline" if not spec else "|".join(spec)


class _Tally:
    def __init__(self):
        self.counts = [0, 0, 0]
        self.magnitudes = [Decimal(0)] * 3
        self.days = set()
        self.instruments = set()

    def add(self, direction, magnitude, day, instrument):
        self.counts[direction] += 1
        self.magnitudes[direction] += magnitude
        self.days.add(day)
        self.instruments.add(instrument)

    def estimate(self, minimum, minimum_days):
        e = estimate_counts(self.counts, self.magnitudes)
        supported = e["n"] >= minimum and len(self.days) >= minimum_days
        return dict(n=e["n"], days=len(self.days), instruments=len(self.instruments),
                    probabilities=e["probabilities"] if supported else None,
                    mean_abs_bp=e["mean_abs_bp"] if supported else None)


def _brier(p, direction):
    # Same unscaled, three-class Brier convention as Pi/Ben score_forecast.
    return sum((p[k] - int(i == direction)) ** 2 for i, k in enumerate(DIRECTIONS))


def _paired_summary(pairs):
    if not pairs:
        return dict(matched=0, days=0, instruments=0, joint_brier=None,
                    comparator_brier=None, joint_minus_comparator=None,
                    equal_day_delta=None, daily=[])
    daily = defaultdict(list)
    for day, instrument, joint, comparator in pairs:
        daily[day].append(joint-comparator)
    a, b = mean(p[2] for p in pairs), mean(p[3] for p in pairs)
    by_day = [dict(day=d.isoformat(), matched=len(v), delta=mean(v))
              for d, v in sorted(daily.items())]
    return dict(matched=len(pairs), days=len(daily),
                instruments=len({p[1] for p in pairs}), joint_brier=a,
                comparator_brier=b, joint_minus_comparator=a-b,
                equal_day_delta=mean(x["delta"] for x in by_day), daily=by_day)


def replay(rows, *, scope, feature_ids, frozen_at, evaluation_start, as_of,
           horizon_minutes, min_observations, min_days):
    """Expanding prior-day replay of ONE frozen feature set and target horizon.

    All comparator training uses the same complete-context matured rows.
    Forecasts within a day use only earlier days' evidence available by the
    first evaluated decision that day. Never treat missing as a negative
    condition. No automatic fallback, promotion, or statistical significance.
    Input is bounded and verified upstream; output is local research evidence.
    """
    ids = tuple(feature_ids)
    if (not _name(scope) or not 2 <= len(ids) <= MAX_FEATURES or
            any(not _name(x) or "|" in x or x == "baseline" for x in ids) or
            len(set(ids)) != len(ids) or type(evaluation_start) is not date or
            type(horizon_minutes) is not int or not 1 <= horizon_minutes <= 390 or
            any(type(n) is not int or n < 1 for n in (min_observations, min_days))):
        raise ValueError("Explicit bounded frozen comparison required")
    freeze, now = _clock(frozen_at), _clock(as_of)
    if freeze.astimezone(ET).date() >= evaluation_start or freeze > now:
        raise ValueError("Freeze definitions before the evaluation day")
    if not isinstance(rows, (list, tuple)) or len(rows) > MAX_ROWS:
        raise ValueError("Bounded existing evidence required")
    specs = _specs(ids)
    joint = _label(ids)
    labels = [_label(spec) for spec in specs]
    groups, mature, seen, seen_ids = defaultdict(list), [], set(), set()
    for row in rows:
        if (not isinstance(row, Evidence) or row.scope != scope or
                not _name(row.instrument) or not _name(row.occurrence_id) or
                not isinstance(row.features, dict) or
                any(not isinstance(v, Context) and v is not None for v in row.features.values())):
            raise ValueError("Mismatched or invalid evidence")
        ref, decision, target = map(_clock, (row.reference_at, row.decision_at, row.target_at))
        day = ref.astimezone(ET).date()
        if (target != ref+timedelta(minutes=horizon_minutes) or
                not ref <= decision < target or decision > now or
                target.astimezone(ET).date() != day):
            raise ValueError("Invalid same-day target or decision clock")
        key = (row.instrument, target)
        if key in seen or row.occurrence_id in seen_ids:
            raise ValueError("Duplicate target or occurrence")
        seen.add(key)
        seen_ids.add(row.occurrence_id)
        if (row.return_bp is None) != (row.outcome_available_at is None):
            raise ValueError("Outcome and actual availability must be paired")
        full_state = _state(row, ids)
        outcome = None
        if row.return_bp is not None:
            available = _clock(row.outcome_available_at)
            if available < target:
                raise ValueError("Outcome predates target")
            if available <= now:
                outcome = outcome_contribution(row.return_bp)
                if full_state is not None:
                    mature.append((available, day, row, outcome))
        if day >= evaluation_start:
            groups[day].append((decision, row, full_state, outcome))
    mature.sort(key=lambda x: (x[0], x[2].occurrence_id))
    tallies = defaultdict(_Tally)
    cursor = 0
    results, pairs = [], {label: [] for label in labels if label != joint}
    counts = dict(evaluation_rows=0, unknown_context=0, pending_outcomes=0,
                  joint_supported=0, joint_scored=0)
    for day, entries in sorted(groups.items()):
        entries.sort(key=lambda x: (x[0], x[1].occurrence_id))
        cutoff = entries[0][0]
        while cursor < len(mature) and mature[cursor][0] <= cutoff:
            available, origin, row, (direction, magnitude) = mature[cursor]
            if origin >= day:
                raise ValueError("Prior-day training invariant violated")
            for spec in specs:
                tallies[(spec, _state(row, spec))].add(
                    direction, magnitude, origin, row.instrument)
            cursor += 1
        # All forecasts for this day freeze at the same evidence cutoff.
        for decision, row, state, outcome in entries:
            counts["evaluation_rows"] += 1
            counts["pending_outcomes"] += int(outcome is None)
            record = dict(occurrence_id=row.occurrence_id, instrument=row.instrument,
                          day=day.isoformat(), decision_at=decision.isoformat(),
                          training_as_of=cutoff.isoformat(), estimates={}, brier={},
                          outcome=None if outcome is None else DIRECTIONS[outcome[0]],
                          status="unknown_context" if state is None else "evaluated")
            if state is None:
                counts["unknown_context"] += 1
                results.append(record)
                continue
            for spec in specs:
                label = _label(spec)
                e = tallies[(spec, _state(row, spec))].estimate(min_observations, min_days)
                record["estimates"][label] = e
                if outcome is not None and e["probabilities"] is not None:
                    record["brier"][label] = _brier(e["probabilities"], outcome[0])
            full = record["estimates"][joint]["probabilities"]
            record["joint_probability_delta"] = {
                label: {direction: full[direction]-e["probabilities"][direction]
                        for direction in DIRECTIONS}
                for label, e in record["estimates"].items()
                if label != joint and full is not None and e["probabilities"] is not None
            }
            if record["estimates"][joint]["probabilities"] is not None:
                counts["joint_supported"] += 1
            else:
                record["status"] = "insufficient_joint_support"
            if joint in record["brier"]:
                counts["joint_scored"] += 1
                for label in pairs:
                    if label in record["brier"]:
                        pairs[label].append((day, row.instrument, record["brier"][joint],
                                             record["brier"][label]))
            results.append(record)
    return dict(scope=scope, features=list(ids), frozen_at=freeze.isoformat(),
                evaluation_start=evaluation_start.isoformat(), as_of=now.isoformat(),
                horizon_minutes=horizon_minutes, min_observations=min_observations,
                min_days=min_days, joint=joint, counts=counts, forecasts=results,
                matched_comparisons={k: _paired_summary(v) for k,v in pairs.items()},
                profitability_evaluated=False, order_authorized=False,
                independent_support_certified=False)
