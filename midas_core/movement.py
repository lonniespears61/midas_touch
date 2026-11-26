"""Exploratory Pi movement measurements. All timestamps denote completed bucket ends."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from statistics import mean, median

from .pythagoras import Measurement, Snapshot, endpoint_return, utc


def historical_scales(prior_days):
    """Oldest to newest, exactly 20 completed sessions of 78 signed block returns (bp)."""
    if len(prior_days) != 20 or any(len(day) != 78 for day in prior_days):
        raise ValueError("Expected twenty prior full session grids")

    def scale(values):
        if any(v is None or not isfinite(v) for v in values):
            return None
        result = median(abs(v) for v in values)
        return result if result > 0 else None

    bins = [scale([v for day in prior_days for v in day[i:i+6]]) for i in range(0,78,6)]
    return bins, scale([v for day in prior_days for v in day])


@dataclass(frozen=True)
class Trend:
    direction: int
    phase: str
    origin: float
    extreme: float
    confirmed: datetime | None
    end: datetime
    displacement_bp: float
    strength: float
    age_minutes: float


def movement_step(previous, opening, close, scale_bp, snapshot: Snapshot):
    """One instrument/session. Pass None after a gap or at each new session."""
    end = utc(snapshot.observed_at)
    formula = "movement.two_scale_5m.v1"

    def result(value, status):
        return Measurement(snapshot, formula, "bp, scale multiples, elapsed minutes", value, status)

    if utc(snapshot.available_at) > utc(snapshot.as_of):
        return result(None, "input_not_available")
    if scale_bp is None or not isfinite(scale_bp) or scale_bp <= 0:
        return result(None, "missing_scale")
    if previous and previous.end >= end:
        raise ValueError("Nonchronological movement update")
    if previous and end-previous.end != timedelta(minutes=5):
        previous = None

    def change(a,b):
        return float(endpoint_return(a,b,"basis_points",snapshot).value)

    origin = previous.origin if previous else opening
    direction = previous.direction if previous else 0
    confirmed = previous.confirmed if previous else None
    displacement = change(origin,close)
    extreme = close
    phase = "ordinary"
    if direction == 0:
        if abs(displacement) >= 2*scale_bp:
            direction = 1 if displacement > 0 else -1
            phase, confirmed = "trend", end
    else:
        extreme = (max if direction > 0 else min)(previous.extreme,close)
        retreat = -direction*change(extreme,close)/scale_bp
        if retreat >= 2:
            direction = -direction
            phase, confirmed = "reversal", end
            origin = extreme = close
            displacement = 0.0
        else:
            phase = "pullback" if retreat >= 1 else "trend"
    age = (end-confirmed).total_seconds()/60 if confirmed else 0
    return result(Trend(direction,phase,origin,extreme,confirmed,end,displacement,
                        abs(displacement)/scale_bp,age),"ready")


@dataclass(frozen=True)
class Outlook:
    continuation_probability: float
    exhaustion_probability: float
    capped_minutes: float

    @classmethod
    def fit(cls, labeled_rows):
        """Development-only (same direction next block, reversal by 15m, capped minutes)."""
        if not labeled_rows:
            raise ValueError("No eligible training outcomes")
        return cls(*(mean(column) for column in zip(*labeled_rows)))
