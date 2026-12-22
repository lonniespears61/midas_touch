"""Research-only validation; evidence references require independent verification."""
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from math import ceil, isfinite, sqrt
from statistics import mean, stdev, NormalDist
import json


def numeric(x):
    return type(x) in (int, float) and isfinite(x)


@dataclass(frozen=True)
class ValidationPlan:
    sessions: tuple[date, ...]
    planning_sd: float
    detectable_effect: float
    target: float = 10.0
    alpha: float = 0.05
    power: float = 0.8

    def __post_init__(self):
        if type(self.sessions) is not tuple or any(type(d) is not date for d in self.sessions):
            raise ValueError('immutable session dates required')
        if tuple(sorted(set(self.sessions))) != self.sessions:
            raise ValueError('sessions must be unique and chronological')
        if not all(numeric(x) for x in (self.planning_sd, self.detectable_effect, self.target, self.alpha, self.power)):
            raise ValueError('invalid numeric plan')
        if self.planning_sd <= 0 or self.detectable_effect <= 0 or not 0 < self.alpha < .5 or not .5 < self.power < 1:
            raise ValueError('invalid planning assumptions')

    @property
    def minimum_sessions(self):
        z = NormalDist()
        return max(30, ceil(((z.inv_cdf(1-self.alpha) + z.inv_cdf(self.power)) * self.planning_sd / self.detectable_effect)**2))

    @property
    def digest(self):
        payload = [ [d.isoformat() for d in self.sessions], self.planning_sd, self.detectable_effect, self.target, self.alpha, self.power ]
        return sha256(json.dumps(payload, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class DailyEvidence:
    session: date
    gross: float
    fees: float
    infrastructure: float
    execution_cost: float
    source: str
    reconciliation_ref: str

    @property
    def net(self):
        if not all(numeric(x) for x in (self.gross, self.fees, self.infrastructure, self.execution_cost)) or min(self.fees, self.infrastructure, self.execution_cost) < 0:
            raise ValueError('invalid costs or gross result')
        return self.gross - self.fees - self.infrastructure - self.execution_cost


def evaluate(plan, daily_net):
    """Legacy descriptive results cannot qualify as evidence."""
    if tuple(d for d, _ in daily_net) != plan.sessions:
        raise ValueError('evaluation dates differ from frozen plan')
    values = [v for _, v in daily_net]
    if not all(numeric(v) for v in values):
        raise ValueError('invalid daily net result')
    n = len(values)
    avg = mean(values) if n else None
    lower = None
    if n >= 2:
        lower = avg - NormalDist().inv_cdf(1-plan.alpha)*max(stdev(values), plan.planning_sd)/sqrt(n)
    return dict(sessions=n, minimum_sessions=plan.minimum_sessions, mean_daily_net=avg,
                approximate_lower_bound=lower, sample_sufficient=n >= plan.minimum_sessions,
                target_supported_under_iid_assumptions=False, activation_authorized=False)


def evaluate_evidence(plan, rows, *, frozen_digest, frozen_at, first_outcome_access_at,
                      freeze_ref, verify_freeze, verify_reconciliation):
    """Require trusted external verifiers; references alone are not proof.

    Verifiers must check independent immutable records, not caller assertions.
    Execution cost must exclude spread/slippage already included in gross fills.
    """
    if not all(isinstance(t, datetime) and t.utcoffset() is not None for t in (frozen_at, first_outcome_access_at)):
        raise ValueError('timezone-aware evidence timestamps required')
    if frozen_digest != plan.digest or frozen_at >= first_outcome_access_at or not freeze_ref or verify_freeze(freeze_ref, frozen_digest, frozen_at, first_outcome_access_at) is not True:
        raise ValueError('unverified precommitment')
    rows = tuple(rows)
    if any(r.source not in ('synthetic', 'replay', 'paper') for r in rows):
        raise ValueError('unknown provenance')
    result = evaluate(plan, [(r.session, r.net) for r in rows])
    sources = {r.source for r in rows}
    if len(sources) > 1:
        raise ValueError('mixed provenance')
    verified = bool(rows) and all(r.reconciliation_ref and verify_reconciliation(r) is True for r in rows)
    result.update(source=next(iter(sources), None), costs_reconciled=verified)
    result['target_supported_under_iid_assumptions'] = bool(sources == {'paper'} and verified and result['sample_sufficient'] and result['approximate_lower_bound'] is not None and result['approximate_lower_bound'] > plan.target)
    return result
