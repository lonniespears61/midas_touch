"""Durable, read-only-market-data Pi/Ben evidence. No broker or order path.

The authorized input adapter verifies source, session, instrument, price basis,
completeness and actual receipt. This ledger matches exact completed-minute
endpoints; it never substitutes another price or backdates knowledge.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from math import isclose, isfinite
import json
import sqlite3

from midas_core.probability_learning import Forecast, LearningKey, score_forecast
from midas_core.pythagoras import Snapshot, endpoint_return, utc


def _iso(value):
    return utc(value).isoformat(timespec='microseconds')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def later_price_revision(prior, evidence):
    """Only a later receipt of the identical endpoint with a changed price."""
    return (prior['price'] != evidence['price'] and
            evidence['available_at'] > prior['available_at'] and
            {k:v for k,v in prior.items() if k not in ('price','available_at')} ==
            {k:v for k,v in evidence.items() if k not in ('price','available_at')})


def _market(key):
    return (key.instrument, key.feed, key.price_basis, key.session_kind)


def _price(value):
    try:
        price = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('Invalid observation price') from exc
    if not price.is_finite() or price <= 0 or not isfinite(float(price)):
        raise ValueError('Invalid observation price')
    return price


@dataclass(frozen=True)
class Observation:
    instrument: str
    feed: str
    price_basis: str
    session_kind: str
    session: int
    event_at: datetime
    available_at: datetime
    price: str
    observation_id: str

    def __post_init__(self):
        if (not all(isinstance(v, str) and v.strip() for v in
                    (*_market(self), self.observation_id)) or
                type(self.session) is not int or self.session < 0):
            raise ValueError('Incomplete observation identity')
        at, available = utc(self.event_at), utc(self.available_at)
        if at.second or at.microsecond or available < at:
            raise ValueError('Expected completed-minute endpoint and actual availability')
        _price(self.price)

    def record(self):
        return dict(market=list(_market(self)), session=self.session,
                    event_at=_iso(self.event_at), available_at=_iso(self.available_at),
                    price=str(_price(self.price)), observation_id=self.observation_id)


class ProspectiveLedger:
    """Persist forecasts before maturity; record delayed outcomes exactly once.

    One private database per provenance (forward_observation or synthetic).
    The default clock is actual UTC; inject a clock only for controlled tests.
    All mutations and the monotonic processing clock are atomic. A consumer
    reads outcome events by sequence, maintaining its own durable checkpoint.
    PersistentLearning stores rolling statistics and its cursor in this same database.
    """
    def __init__(self, path, *, provenance, clock=None):
        if provenance not in ('forward_observation', 'synthetic'):
            raise ValueError('Explicit prospective or synthetic provenance required')
        self.provenance = provenance
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.db = sqlite3.connect(path, timeout=15)
        try:
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS forecasts (
                    id TEXT PRIMARY KEY, market TEXT NOT NULL, session INTEGER NOT NULL,
                    target_at TEXT NOT NULL, recorded_at TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS forecast_target
                    ON forecasts(market, session, target_at);
                CREATE TABLE IF NOT EXISTS endpoints (
                    market TEXT NOT NULL, session INTEGER NOT NULL, target_at TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY(market,session,target_at));
                CREATE TABLE IF NOT EXISTS outcomes (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    forecast_id TEXT NOT NULL UNIQUE REFERENCES forecasts(id),
                    evaluated_at TEXT NOT NULL, payload TEXT NOT NULL);
                """)
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.execute("INSERT OR IGNORE INTO metadata VALUES ('provenance',?)",
                                (provenance,))
                actual = self.db.execute("SELECT value FROM metadata WHERE name='provenance'").fetchone()[0]
                if actual != provenance:
                    raise ValueError('Cannot mix ledger provenance')
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def _now(self):
        now = utc(self.clock())
        stamp = _iso(now)
        previous = self.db.execute("SELECT value FROM metadata WHERE name='processing_clock'").fetchone()
        if previous and stamp < previous[0]:
            raise ValueError('Processing clock moved backward')
        self.db.execute("INSERT OR REPLACE INTO metadata VALUES ('processing_clock',?)",
                        (stamp,))
        return now

    def record_forecast(self, forecast, reference):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            return self._record_forecast(forecast, reference, now=self._now())

    def _record_forecast(self, forecast, reference, *, now):
        """Caller holds the ledger transaction."""
        if not isinstance(forecast, Forecast) or not isinstance(forecast.key, LearningKey):
            raise ValueError('Expected Pi forecast')
        if not isinstance(reference, Observation):
            raise ValueError('Expected collector reference observation')
        f, k = forecast, forecast.key
        ref, decision, target = map(utc, (f.reference_at, f.decision_at, f.target_at))
        if (_market(k) != _market(reference) or f.session != reference.session or
                type(f.session) is not int or ref != utc(reference.event_at) or
                not ref <= utc(reference.available_at) <= decision < target or
                target != ref + timedelta(minutes=k.horizon_minutes)):
            raise ValueError('Forecast and reference identity or availability mismatch')
        p, m = f.probabilities, f.mean_abs_bp
        if type(f.n) is not int or f.n < 0:
            raise ValueError('Invalid forecast support')
        if f.n == 0:
            if p is not None or m is not None:
                raise ValueError('Unsupported non-abstaining forecast')
        elif (not isinstance(p, tuple) or len(p) != 3 or
              any(type(x) not in (int, float) or not isfinite(x) or not 0 <= x <= 1 for x in p) or
              not isclose(sum(p), 1.0, rel_tol=0, abs_tol=1e-12) or
              type(m) not in (int, float) or not isfinite(m) or m < 0):
            raise ValueError('Invalid probability or magnitude')
        payload = dict(key=asdict(k), session=f.session, reference_at=_iso(ref),
                       decision_at=_iso(decision), target_at=_iso(target),
                       n=f.n, probabilities=p, mean_abs_bp=m, reference=reference.record())
        identity = sha256(_json([asdict(k),f.session,_iso(target)]).encode()).hexdigest()
        encoded = _json(payload)
        prior = self.db.execute('SELECT payload FROM forecasts WHERE id=?',
                                (identity,)).fetchone()
        if prior:
            if prior[0] != encoded:
                raise ValueError('Conflicting forecast; original is immutable')
            return identity
        if not decision <= now < target:
            raise ValueError('Forecast must be committed before target time')
        self.db.execute('INSERT INTO forecasts VALUES (?,?,?,?,?,?)',
                        (identity, _json(_market(k)), f.session, _iso(target), _iso(now), encoded))
        return identity

    def accept(self, observation, *, keep_first_on_price_revision=False):
        """Grade matching forecasts when the correct endpoint actually arrives.

        A late observation can grade an old forecast even after session end or
        learning-window expiry. Grade once; no overwrite on provider correction.
        An unmatched endpoint does not cause a retrospective forecast.
        """
        if not isinstance(observation, Observation):
            raise ValueError('Expected collector observation')
        evidence = observation.record()
        market, session, target = _json(evidence['market']), observation.session, evidence['event_at']
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            now = self._now()
            if utc(observation.available_at) > now:
                raise ValueError('Observation not yet available')
            old = self.db.execute('SELECT payload FROM endpoints WHERE market=? AND session=? AND target_at=?',
                                  (market, session, target)).fetchone()
            if old:
                prior = json.loads(old[0])
                if ({k:v for k,v in prior.items() if k != 'available_at'} !=
                        {k:v for k,v in evidence.items() if k != 'available_at'} or
                        evidence['available_at'] < prior['available_at']):
                    if keep_first_on_price_revision and later_price_revision(prior,evidence):
                        # The collector retains both raw captures. Keep the
                        # first grade for observation-only forward learning.
                        return []
                    raise ValueError('Conflicting endpoint; reconcile without rewriting evidence')
                return []
            rows = self.db.execute("""
                SELECT f.id,f.payload,f.recorded_at FROM forecasts f
                LEFT JOIN outcomes o ON o.forecast_id=f.id
                WHERE f.market=? AND f.session=? AND f.target_at=? AND o.forecast_id IS NULL
                ORDER BY f.id
                """, (market, session, target)).fetchall()
            if not rows:
                return []
            self.db.execute('INSERT INTO endpoints VALUES (?,?,?,?)',
                            (market, session, target, _json(evidence)))
            result = []
            for ident, encoded, recorded in rows:
                saved = json.loads(encoded)
                f = Forecast(LearningKey(**saved['key']), saved['session'],
                             datetime.fromisoformat(saved['reference_at']),
                             datetime.fromisoformat(saved['decision_at']),
                             datetime.fromisoformat(saved['target_at']),
                             saved['n'], tuple(saved['probabilities']) if saved['probabilities'] is not None else None,
                             saved['mean_abs_bp'])
                observed = endpoint_return(saved['reference']['price'], observation.price, 'basis_points',
                                           Snapshot(observation.observation_id, observation.event_at,
                                                    observation.available_at, now))
                grade = score_forecast(f, observed.value)
                event = dict(provenance=self.provenance, forecast_id=ident, forecast=saved,
                             recorded_at=recorded, target_observation=evidence,
                             evaluated_at=_iso(now), observed_return_bp=str(observed.value), **grade)
                cursor = self.db.execute('INSERT INTO outcomes(forecast_id,evaluated_at,payload) VALUES (?,?,?)',
                                         (ident, _iso(now), _json(event)))
                result.append(dict(sequence=cursor.lastrowid, **event))
            return result

    def outcomes_since(self, sequence=0, *, limit=1000):
        """Stable cursor for downstream exactly-once checkpointing."""
        if type(sequence) is not int or sequence < 0 or type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError('Invalid evidence cursor or limit')
        rows = self.db.execute('SELECT sequence,payload FROM outcomes WHERE sequence>? ORDER BY sequence LIMIT ?',
                               (sequence, limit))
        return [dict(sequence=seq, **json.loads(payload)) for seq,payload in rows]

    def coverage(self, session, *, as_of):
        """Point-in-time counts; pending targets are not failed predictions."""
        if type(session) is not int or session < 0:
            raise ValueError('Invalid session')
        now = utc(as_of)
        if now > utc(self.clock()):
            raise ValueError('Cannot review future evidence')
        stamp = _iso(now)
        rows = self.db.execute("""
            SELECT f.target_at,o.payload FROM forecasts f
            LEFT JOIN outcomes o ON o.forecast_id=f.id AND o.evaluated_at<=?
            WHERE f.session=? AND f.recorded_at<=?
            """, (stamp, session, stamp))
        counts = dict(issued=0, scored=0, abstained=0, awaiting_target=0,
                      awaiting_data=0, delayed=0)
        for target, outcome in rows:
            counts['issued'] += 1
            if outcome is None:
                counts['awaiting_target' if target > stamp else 'awaiting_data'] += 1
            else:
                event = json.loads(outcome)
                counts[event['status']] += 1
                if event['target_observation']['available_at'] > target:
                    counts['delayed'] += 1
        return dict(provenance=self.provenance, session=session, as_of=stamp, **counts)
