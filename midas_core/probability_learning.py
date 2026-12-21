"""Bounded, incremental Pi outcome statistics; no trading or model selection."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from math import isfinite


@dataclass(frozen=True)
class LearningKey:
    instrument: str
    feed: str
    price_basis: str
    session_kind: str
    method: str  # versioned pattern, lookback, reset and feature definition
    horizon_minutes: int
    window_sessions: int

    def __post_init__(self):
        if not all(isinstance(v, str) and v.strip() for v in (
                self.instrument, self.feed, self.price_basis, self.session_kind, self.method)):
            raise ValueError('Incomplete learning identity')
        if any(type(v) is not int or v <= 0 for v in (self.horizon_minutes, self.window_sessions)):
            raise ValueError('Positive horizon and learning window required')


@dataclass(frozen=True)
class Forecast:
    """Snapshot before the target occurs. Caller preserves it unchanged."""
    key: LearningKey
    session: int
    reference_at: datetime
    decision_at: datetime
    target_at: datetime
    n: int
    probabilities: tuple | None  # up, down, unchanged
    mean_abs_bp: float | None


def _return(value):
    try:
        value = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('Invalid outcome') from exc
    if not value.is_finite() or not isfinite(float(value)):
        raise ValueError('Nonfinite outcome')
    return value


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError('Offset-aware timestamp required')
    return value.astimezone(timezone.utc)


class RollingTally:
    """One method/profile. Caller supplies verified exchange-session ordinals.

    Advance on every eligible session, including no-observation sessions. One
    observation per target per profile; delayed outcomes may enter while their
    originating session remains retained. Caller verifies source, session,
    pattern and endpoint identity. In-memory kernel; persistence is separate.
    """
    def __init__(self, key):
        self.key = key
        self._session = None
        self._as_of = None
        self._buckets = deque()
        self._by_session = {}
        self._counts = [0, 0, 0]
        self._magnitudes = [Decimal(0)] * 3

    def advance(self, session):
        if type(session) is not int or session < 0 or (self._session is not None and session < self._session):
            raise ValueError('Session clock must advance monotonically')
        self._session = session
        cutoff = session - self.key.window_sessions + 1
        while self._buckets and self._buckets[0] < cutoff:
            for direction, magnitude in self._by_session.pop(self._buckets.popleft()).values():
                self._counts[direction] -= 1
                self._magnitudes[direction] -= magnitude

    def observe(self, *, key, session, reference_at, decision_at, target_at, available_at, as_of, return_bp):
        if key != self.key or type(session) is not int or self._session is None or not self._session - key.window_sessions < session <= self._session or session < 0:
            raise ValueError('Mismatched profile or expired/unadvanced session')
        reference, decision, target, available, now = map(_utc, (reference_at, decision_at, target_at, available_at, as_of))
        if target != reference + timedelta(minutes=key.horizon_minutes) or not reference <= decision < target <= available <= now:
            raise ValueError('Outcome not mature and available at decision clock')
        self._check_clock(now)
        contribution = outcome_contribution(return_bp)
        direction = contribution[0]
        bucket = self._by_session.get(session)
        if bucket is None:
            bucket = self._by_session[session] = {}
            # At most window_sessions entries; inserting a delayed session is bounded.
            self._buckets = deque(sorted((*self._buckets, session)))
        if target in bucket:
            if bucket[target] != contribution:
                raise ValueError('Conflicting outcome; reconcile before learning')
            self._as_of = now
            return False
        bucket[target] = contribution
        self._counts[direction] += 1
        self._magnitudes[direction] += contribution[1]
        self._as_of = now
        return True

    def estimate(self):
        return estimate_counts(self._counts, self._magnitudes)


    def _check_clock(self, now):
        if self._as_of is not None and now < self._as_of:
            raise ValueError('Knowledge clock cannot move backward')

    def forecast(self, *, session, reference_at, decision_at):
        """Freeze the current probabilities before learning the target outcome."""
        reference, decision = map(_utc, (reference_at, decision_at))
        target = reference + timedelta(minutes=self.key.horizon_minutes)
        if type(session) is not int or session != self._session or not reference <= decision < target:
            raise ValueError('Forecast must be for the current session and a future target')
        self._check_clock(decision)
        e = self.estimate()
        self._as_of = decision
        return Forecast(self.key, session, reference, decision, target, e['n'],
                        tuple(e['probabilities'].values()) if e['n'] else None,
                        e['mean_abs_bp'])

    def learn(self, forecast, *, key, session, target_at, available_at, as_of, return_bp):
        """Score an original forecast and update once, even after an abstention.

        Caller supplies the preserved forecast and verified matching outcome.
        Scores are diagnostics, not a trading decision or a method promotion.
        """
        if not isinstance(forecast, Forecast) or key != self.key or key != forecast.key or session != forecast.session or _utc(target_at) != forecast.target_at:
            raise ValueError('Outcome does not match forecast identity')
        grade = score_forecast(forecast, return_bp)
        added = self.observe(key=key, session=session, reference_at=forecast.reference_at,
                             decision_at=forecast.decision_at, target_at=target_at,
                             available_at=available_at, as_of=as_of, return_bp=return_bp)
        if not added:
            grade.update(status='duplicate', brier=None, magnitude_error_bp=None)
        return grade


def score_forecast(forecast, return_bp):
    """Score frozen probabilities without mutating any learning statistics."""
    if not isinstance(forecast, Forecast):
        raise ValueError('Expected preserved forecast')
    value = _return(return_bp)
    direction = 0 if value > 0 else 1 if value < 0 else 2
    p = forecast.probabilities
    key = forecast.key
    return dict(status='scored' if p is not None else 'abstained',
                method=key.method, window_sessions=key.window_sessions,
                horizon_minutes=key.horizon_minutes,
                direction=('up', 'down', 'unchanged')[direction],
                brier=None if p is None else sum((x - int(i == direction)) ** 2 for i, x in enumerate(p)),
                magnitude_error_bp=None if forecast.mean_abs_bp is None else
                abs(forecast.mean_abs_bp - float(abs(value))))


def outcome_contribution(return_bp):
    """Shared three-way outcome classification and magnitude."""
    value = _return(return_bp)
    return (0 if value > 0 else 1 if value < 0 else 2, abs(value))


def estimate_counts(counts, magnitudes):
    """Shared estimator for in-memory and durable rolling tallies."""
    n = sum(counts)
    labels = ('up', 'down', 'unchanged')
    return dict(status='exploratory' if n else 'insufficient_data', n=n,
                probabilities=dict(zip(labels, (c/n if n else None for c in counts))),
                mean_abs_bp=float(sum(magnitudes)/n) if n else None)
