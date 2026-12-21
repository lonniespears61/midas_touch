"""Instrument-independent, offline Pi forecasts. No orders or broker access."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite

import numpy as np
from research.probability_baseline import HORIZONS, LOOKBACK, forward
from research.magnitude_probability import rows, group
from research.sequence_probability import stats, add, estimate, LABELS

MINUTE = timedelta(minutes=1)


def utc(t):
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError('Offset-aware timestamps required')
    return t.astimezone(timezone.utc)


@dataclass(frozen=True)
class Market:
    instrument_id: str  # stable identifier; option IDs include exact contract
    asset_class: str
    feed: str
    price_basis: str
    session_kind: str

    def __post_init__(self):
        if self.asset_class not in ('equity', 'option') or not all(
            isinstance(s, str) and s.strip() for s in
            (self.instrument_id, self.feed, self.price_basis, self.session_kind)
        ):
            raise ValueError('Invalid market identity')


@dataclass(frozen=True)
class Close:
    end: datetime
    available: datetime
    price: float


@dataclass(frozen=True)
class Session:
    market: Market
    start: datetime
    end: datetime
    closes: tuple[Close, ...]

    def segments(self, as_of):
        """Validate inputs, split at missing minutes, never fabricate closes."""
        start, stop, now = map(utc, (self.start, self.end, as_of))
        if stop <= start or any(t.second or t.microsecond for t in (start, stop)):
            raise ValueError('Invalid session boundaries')
        segment = []
        prev = start
        for b in self.closes:
            end, available = utc(b.end), utc(b.available)
            if not (prev < end <= stop and start < end <= available <= now) or end.second or end.microsecond:
                raise ValueError('Unordered, out-of-session or unavailable close')
            if isinstance(b.price, bool) or not isfinite(b.price) or b.price <= 0:
                raise ValueError('Invalid close price')
            if segment and end - prev != MINUTE:
                yield tuple(segment)
                segment = []
            segment.append(b)
            prev = end
        if segment:
            yield tuple(segment)


def clock(session, end):
    return int((utc(end) - utc(session.start)).total_seconds() // 1800)


class ProbabilityEngine:
    """Fit on completed, known sessions; forecast using an explicit cutoff."""
    def __init__(self, sessions, cutoff):
        self.cutoff = utc(cutoff)
        data = defaultdict(list)
        last = {}
        for s in sorted(sessions, key=lambda s: utc(s.start)):
            if utc(s.end) > self.cutoff or (s.market in last and utc(s.start) < last[s.market]):
                raise ValueError('Training sessions overlap or are not complete')
            last[s.market] = utc(s.end)
            for seg in s.segments(self.cutoff):
                c = np.array([b.price for b in seg], dtype=float)
                known = [utc(b.available) for b in seg]
                eligible = {i for i in range(LOOKBACK, len(seg))
                            if max(known[i-LOOKBACK:i+1]) < utc(seg[i].end) + MINUTE}
                for h in HORIZONS:
                    for i, (_, feature, outcome) in enumerate(rows(c, h), LOOKBACK):
                        if i in eligible:
                            data[s.market, h].append((clock(s, seg[i].end), feature, outcome))
        self._profiles = {}
        for key, rec in data.items():
            edges = np.quantile([f for _, f, _ in rec], [1/3, 2/3], axis=0).T
            pool, joint = stats(), defaultdict(stats)
            for t, f, v in rec:
                add(pool, v)
                add(joint[t, group(f, edges)], v)
            self._profiles[key] = (edges, pool, dict(joint))

    def predict(self, session, as_of):
        now = utc(as_of)
        if now < self.cutoff:
            raise ValueError('Forecast precedes training cutoff')
        if not utc(session.start) <= now < utc(session.end):
            raise ValueError('Decision outside session')
        segments = list(session.segments(now))
        abstain = lambda h, reason: dict(horizon_minutes=h, status=reason)
        seg = segments[-1] if segments else ()
        if not seg or now - utc(seg[-1].end) >= MINUTE:
            return [abstain(h, 'missing_current_close') for h in HORIZONS]
        if len(seg) < LOOKBACK + 1:
            return [abstain(h, 'warmup_or_gap') for h in HORIZONS]
        c = np.array([b.price for b in seg[-LOOKBACK-1:]], dtype=float)
        feature = (float(forward(c, LOOKBACK)[0]), float(np.abs(forward(c, 1)).sum()))
        results = []
        for h in HORIZONS:
            target = utc(seg[-1].end) + h * MINUTE
            if target > utc(session.end) or target <= now:
                results.append(abstain(h, 'outside_session_horizon'))
                continue
            profile = self._profiles.get((session.market, h))
            if profile is None:
                results.append(abstain(h, 'no_matching_history'))
                continue
            edges, pool, joint = profile
            base = estimate(pool)
            conditional = joint.get((clock(session, seg[-1].end), group(feature, edges)))
            size = estimate(conditional, pool) if conditional is not None else base
            outcomes = {label: {'probability': float(p), 'mean_abs_bp': float(m) if isfinite(m) else None}
                        for label, p, m in zip(LABELS, base['probability'], base['conditional_mean_abs_bp'])}
            results.append(dict(horizon_minutes=h, status='exploratory', market=session.market.__dict__.copy(),
                                decision_at=now.isoformat(), price_at=utc(seg[-1].end).isoformat(),
                                reference_price=float(c[-1]), target_at=target.isoformat(),
                                trained_through=self.cutoff.isoformat(), outcomes=outcomes,
                                direction_model='pooled_frequency', direction_n=base['n'],
                                magnitude_model='clock_magnitude' if conditional is not None else 'pooled',
                                magnitude_n=size['n'], expected_abs_bp=size['mean_abs_bp']))
        return results
