"""Research-only daily net P&L validation against an independently frozen plan."""
from dataclasses import dataclass
from datetime import date
from math import ceil, isfinite, sqrt
from statistics import mean, stdev, NormalDist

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
            raise ValueError("immutable session dates required")
        if tuple(sorted(set(self.sessions))) != self.sessions:
            raise ValueError("sessions must be unique and chronological")
        if not all(isfinite(x) for x in (self.planning_sd, self.detectable_effect, self.target, self.alpha, self.power)):
            raise ValueError("nonfinite plan")
        if self.planning_sd <= 0 or self.detectable_effect <= 0 or not 0 < self.alpha < .5 or not .5 < self.power < 1:
            raise ValueError("invalid planning assumptions")

    @property
    def minimum_sessions(self):
        z = NormalDist()
        return max(30, ceil(((z.inv_cdf(1-self.alpha) + z.inv_cdf(self.power)) * self.planning_sd / self.detectable_effect)**2))

def evaluate(plan: ValidationPlan, daily_net: list[tuple[date, float]]) -> dict:
    """Descriptive normal approximation; never grants strategy activation.

    Caller must freeze the plan independently before outcomes are accessed,
    supply all scheduled sessions including idle days, and reconcile costs.
    Serial dependence and multiple testing require separate analysis.
    """
    if tuple(d for d, _ in daily_net) != plan.sessions:
        raise ValueError("evaluation dates differ from frozen plan")
    values = [v for _, v in daily_net]
    if any(type(v) not in (int, float) or not isfinite(v) for v in values):
        raise ValueError("invalid daily net result")
    n = len(values)
    avg = mean(values) if n else None
    lower = None
    if n >= 2:
        # Use the planning volatility as a floor, even for constant fixtures.
        se = max(stdev(values), plan.planning_sd) / sqrt(n)
        lower = avg - NormalDist().inv_cdf(1-plan.alpha)*se
    return {"sessions": n, "minimum_sessions": plan.minimum_sessions,
            "mean_daily_net": avg, "approximate_lower_bound": lower,
            "sample_sufficient": n >= plan.minimum_sessions,
            "target_supported_under_iid_assumptions": n >= plan.minimum_sessions and lower is not None and lower > plan.target,
            "activation_authorized": False}
