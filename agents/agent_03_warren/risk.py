"""Warren deterministic risk skeleton. Unresolved policies fail closed."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str


class Warren:
    def __init__(self, max_exposure=Decimal("0.20")):
        self.max_exposure = Decimal(str(max_exposure))

    def assess(self, equity: Decimal, committed: Decimal, proposed_cost: Decimal) -> RiskDecision:
        if equity <= 0 or committed < 0 or proposed_cost <= 0:
            return RiskDecision(False, "invalid_account_or_cost")
        if proposed_cost > equity * self.max_exposure:
            return RiskDecision(False, "single_trade_exposure_exceeded")
        if committed + proposed_cost > equity:
            return RiskDecision(False, "insufficient_uncommitted_equity")
        return RiskDecision(True, "approved")

    def record(self, decision_id, timestamp, joe_decision_id, equity, committed,
               proposed_cost, rules_version="warren-v1"):
        result = self.assess(Decimal(str(equity)), Decimal(str(committed)), Decimal(str(proposed_cost)))
        return {
            "id": decision_id, "agent": "Warren", "type": "risk_decision",
            "timestamp": timestamp, "rules_version": rules_version,
            "input_ids": [joe_decision_id], "approved": result.approved,
            "reason": result.reason, "equity": str(equity),
            "committed": str(committed), "proposed_cost": str(proposed_cost),
            "paper_only": True,
        }

