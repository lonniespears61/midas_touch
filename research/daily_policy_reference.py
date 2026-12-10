"""Offline policy reference; not connected to broker or production runtime."""
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class Policy:
    target: Decimal = Decimal("10")
    anomalies: int = 0
    remaining_sessions: int = 0
    manual_hold: bool = False
    research_hold: bool = False

    def __post_init__(self):
        if not isinstance(self.target, Decimal) or not self.target.is_finite() or self.target <= 0:
            raise ValueError("Invalid target")
        if self.anomalies < 0 or self.remaining_sessions < 0:
            raise ValueError("Invalid counters")

    def entry_allowed(self, daily_net: Decimal, worst_additional_loss: Decimal) -> bool:
        if not all(isinstance(x, Decimal) and x.is_finite() for x in (daily_net, worst_additional_loss)):
            return False
        return (not self.manual_hold and not self.research_hold
                and self.remaining_sessions == 0 and daily_net > -self.target
                and worst_additional_loss >= 0
                and daily_net - worst_additional_loss >= -self.target)

    def anomaly(self, pattern_identified: bool = False):
        from dataclasses import replace
        n = self.anomalies + 1
        return replace(self, anomalies=n, remaining_sessions=max(n, self.remaining_sessions),
                       manual_hold=self.manual_hold or (n >= 4 and not pattern_identified),
                       research_hold=True)

    def complete_research(self, continuing_risk: bool):
        from dataclasses import replace
        return replace(self, research_hold=continuing_risk)

    def complete_suspended_session(self):
        """Caller must verify a distinct full exchange session elapsed."""
        from dataclasses import replace
        return replace(self, remaining_sessions=max(0, self.remaining_sessions - 1))

    def authorize_resume(self, *, authorized: bool):
        """Caller must independently authenticate Lonnie and audit authorization."""
        from dataclasses import replace
        if authorized is not True:
            raise PermissionError("Manual authorization required")
        return replace(self, manual_hold=False)
