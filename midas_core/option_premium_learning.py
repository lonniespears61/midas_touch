"""Exact-contract premium observation adapter for Pi/Ben; no broker calls.

Input must already be verified by the authorized data interface. No timestamp
rounding, quote/trade substitution, cross-contract training or execution.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json

from midas_core.market_learning_bridge import current_session
from midas_core.persistent_probability_learning import PersistentLearning
from midas_core.probability_learning import LearningKey
from midas_core.probability_replay import HORIZONS
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger, _iso, _json, _price
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

MINUTE = timedelta(minutes=1)
BASES = ('option_bid', 'option_ask', 'option_midpoint', 'option_trade')


def _premium(value):
    return format(_price(value).normalize(), 'f')


@dataclass(frozen=True)
class OptionContract:
    provider_id: str
    underlying: str
    expiration: date
    strike: str
    right: str
    multiplier: int | None = None

    def __post_init__(self):
        if (not all(isinstance(v, str) and v.strip() for v in
                    (self.provider_id, self.underlying))
                or type(self.expiration) is not date
                or self.right not in ('call', 'put')
                or (self.multiplier is not None and
                    (type(self.multiplier) is not int or self.multiplier <= 0))):
            raise ValueError('Incomplete exact option identity')
        _price(self.strike)

    @property
    def instrument(self):
        return 'option:' + _json([self.provider_id, self.underlying,
                                  self.expiration.isoformat(), _premium(self.strike),
                                  self.right, self.multiplier])


class OptionPremiumLearning:
    """One authorized exact contract, verified feed and regular session.

    The caller must verify inventory admission (same-day SPY or actual held
    contract), provider event time, price semantics and supported session.
    Start/end are explicitly supplied verified provider bounds, conservatively
    restricted to the existing core-session calendar. No implicit 16:15 close.
    Use the same prospective ledger and session clock as the equity bridge.
    """

    def __init__(self, ledger, contract, *, feed, start, end, held=False):
        if not isinstance(ledger, ProspectiveLedger) or not isinstance(contract, OptionContract):
            raise ValueError('Expected existing ledger and exact option contract')
        self.start, self.end = utc(start), utc(end)
        day = self.start.astimezone(ET).date()
        bounds = session_hours(day)
        if (not isinstance(feed, str) or not feed.strip()
                or type(held) is not bool
                or self.start.second or self.start.microsecond
                or self.end.second or self.end.microsecond
                or not bounds or not bounds[0] <= self.start < self.end <= bounds[1]
                or contract.expiration < day
                or not (held or (contract.underlying == 'SPY' and contract.expiration == day))):
            raise ValueError('Unverified option admission or session bounds')
        self.ledger, self.contract, self.feed = ledger, contract, feed
        self.session = current_session(self.start)
        self.learning = PersistentLearning(ledger)

    def _identity(self, basis, event_at):
        return sha256(_json([self.contract.instrument, self.feed, basis,
                             self.session, _iso(event_at)]).encode()).hexdigest()

    def _check(self, obs):
        if (not isinstance(obs, Observation) or obs.instrument != self.contract.instrument
                or obs.feed != self.feed or obs.price_basis not in BASES
                or obs.session_kind != 'regular' or obs.session != self.session
                or not self.start < utc(obs.event_at) <= self.end
                or obs.observation_id != self._identity(obs.price_basis, obs.event_at)):
            raise ValueError('Option observation outside exact market/session identity')

    def observation(self, *, basis, event_at, available_at, price):
        """Normalize one independently verified positive minute endpoint.

        Actual quote/trade event time and actual receipt are required. Zero bids,
        missing values and intraminute snapshots are not eligible endpoints.
        Do not substitute a stale last price or round provider event timestamps.
        """
        event_at, available_at = utc(event_at), utc(available_at)
        ident = self._identity(basis, event_at)
        obs = Observation(self.contract.instrument, self.feed, basis, 'regular',
                          self.session, event_at, available_at, _premium(price), ident)
        self._check(obs)
        return obs

    def quote(self, *, event_at, available_at, bid=None, ask=None):
        """Same-event verified bid/ask only; midpoint requires both positive sides.

        Missing or zero sides remain missing. A crossed quote is rejected.
        The caller verifies that both prices really share this event timestamp.
        """
        sides = {}
        for basis, value in (('option_bid', bid), ('option_ask', ask)):
            if value is None:
                continue
            number = Decimal(str(value))
            if not number.is_finite() or number < 0:
                raise ValueError('Invalid quote side')
            if number > 0:
                sides[basis] = number
        if len(sides) == 2:
            b, a = sides['option_bid'], sides['option_ask']
            if b > a:
                raise ValueError('Crossed option quote')
            sides['option_midpoint'] = (b + a) / 2
        return {basis: self.observation(basis=basis, event_at=event_at,
                                       available_at=available_at, price=value)
                for basis, value in sides.items()}

    def key(self, basis, horizon, window):
        if (basis not in BASES or type(horizon) is not int or horizon not in HORIZONS
                or type(window) is not int or not 1 <= window <= 90):
            raise ValueError('Unapproved exploratory horizon, basis or window')
        return LearningKey(self.contract.instrument, self.feed, basis, 'regular',
                           'option-premium.v1:pooled', horizon, window)

    def issue(self, reference, *, horizon, window=5):
        self._check(reference)
        now = utc(self.ledger.clock())
        ref = utc(reference.event_at)
        key = self.key(reference.price_basis, horizon, window)
        if (not ref <= utc(reference.available_at) <= now < ref + MINUTE
                or ref + horizon * MINUTE > self.end):
            raise ValueError('Stale reference or target beyond verified session')
        return self.learning.issue(key, reference)

    def accept(self, observation):
        """Grade previously frozen exact targets, even after close/expiry."""
        self._check(observation)
        return self.ledger.accept(observation)

    def learn(self):
        return self.learning.learn(current_session(utc(self.ledger.clock())))

    def path(self, forecast_id, observations, *, as_of):
        """Describe a frozen forecast's observed minute path, not intraminute extrema.

        Caller supplies authorized retained endpoints from the common read
        interface. No duplicate raw-data store. Gaps remain explicit, and no
        reversal is inferred across a gap. Late evidence may improve coverage.
        """
        now = utc(as_of)
        if now > utc(self.ledger.clock()):
            raise ValueError('Cannot inspect future evidence')
        row = self.ledger.db.execute('SELECT payload FROM forecasts WHERE id=?',
                                     (forecast_id,)).fetchone()
        if not row:
            raise ValueError('Unknown frozen forecast')
        saved = json.loads(row[0])
        key = LearningKey(**saved['key'])
        if key != self.key(key.price_basis, key.horizon_minutes, key.window_sessions):
            raise ValueError('Forecast does not match option profile')
        raw = saved['reference']
        ref = Observation(*raw['market'], raw['session'],
                          datetime.fromisoformat(raw['event_at']),
                          datetime.fromisoformat(raw['available_at']),
                          raw['price'], raw['observation_id'])
        self._check(ref)
        start, target = utc(ref.event_at), datetime.fromisoformat(saved['target_at'])
        if now < target or target > self.end or utc(ref.available_at) > now:
            raise ValueError('Path target not mature in verified session')
        points = {start: Decimal(ref.price)}
        # Reuse the immutable graded endpoint when it was known by the cutoff.
        # Do not let an alternate caller-supplied price contradict that evidence.
        outcome = self.ledger.db.execute(
            'SELECT payload FROM outcomes WHERE forecast_id=? AND evaluated_at<=?',
            (forecast_id, _iso(now))).fetchone()
        if outcome:
            endpoint = json.loads(outcome[0])['target_observation']
            points[target] = Decimal(endpoint['price'])
        for obs in observations:
            self._check(obs)
            t = utc(obs.event_at)
            if (obs.price_basis != ref.price_basis or not start <= t <= target
                    or utc(obs.available_at) > now):
                raise ValueError('Path evidence outside frozen market, horizon or knowledge clock')
            p = Decimal(obs.price)
            if t in points and points[t] != p:
                raise ValueError('Conflicting path endpoint')
            points[t] = p
        expected = [start + i * MINUTE for i in range(key.horizon_minutes + 1)]
        missing = [t for t in expected if t not in points]
        low_at = min(sorted(points), key=points.__getitem__)
        high_at = max(sorted(points), key=points.__getitem__)
        previous = None
        direction = 0
        reversals = []
        for t in expected:
            if t not in points:
                previous, direction = None, 0
                continue
            p = points[t]
            if previous is not None:
                change = (p > previous) - (p < previous)
                if change:
                    if direction and change != direction:
                        reversals.append(t)
                    direction = change
            previous = p
        offset = lambda t: int((t - start) / MINUTE)
        return dict(provenance=self.ledger.provenance, forecast_id=forecast_id,
                    price_basis=ref.price_basis, as_of=_iso(now),
                    horizon_minutes=key.horizon_minutes, complete=not missing,
                    observed_points=len(points), missing_minutes=[offset(t) for t in missing],
                    low=str(points[low_at]), low_minute=offset(low_at),
                    high=str(points[high_at]), high_minute=offset(high_at),
                    endpoint_change=str(points[target] - points[start]) if target in points else None,
                    reversal_minutes=[offset(t) for t in reversals])
