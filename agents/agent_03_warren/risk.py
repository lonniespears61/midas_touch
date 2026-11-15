from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str

class Warren:
    """Independent deterministic risk policy; never submits orders."""
    def __init__(self, max_exposure=Decimal('0.20')):
        self.max_exposure = Decimal(str(max_exposure))

    def assess(self, equity: Decimal, committed: Decimal, proposed_cost: Decimal) -> RiskDecision:
        if equity <= 0 or committed < 0 or proposed_cost <= 0:
            return RiskDecision(False, 'invalid_account_or_cost')
        if proposed_cost > equity * self.max_exposure:
            return RiskDecision(False, 'single_trade_exposure_exceeded')
        if committed + proposed_cost > equity:
            return RiskDecision(False, 'insufficient_uncommitted_equity')
        return RiskDecision(True, 'approved')
