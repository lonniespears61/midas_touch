"""Bounded, incremental Pi outcome statistics; no trading or model selection."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal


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
        value = Decimal(str(return_bp))
        if not value.is_finite():
            raise ValueError('Nonfinite outcome')
        direction = 0 if value > 0 else 1 if value < 0 else 2
        contribution = (direction, abs(value))
        bucket = self._by_session.get(session)
        if bucket is None:
            bucket = self._by_session[session] = {}
            # At most window_sessions entries; inserting a delayed session is bounded.
            self._buckets = deque(sorted((*self._buckets, session)))
        if target in bucket:
            if bucket[target] != contribution:
                raise ValueError('Conflicting outcome; reconcile before learning')
            return False
        bucket[target] = contribution
        self._counts[direction] += 1
        self._magnitudes[direction] += contribution[1]
        return True

    def estimate(self):
        n = sum(self._counts)
        labels = ('up', 'down', 'unchanged')
        return dict(status='exploratory' if n else 'insufficient_data', n=n,
                    probabilities=dict(zip(labels, (c/n if n else None for c in self._counts))),
                    mean_abs_bp=float(sum(self._magnitudes)/n) if n else None)
