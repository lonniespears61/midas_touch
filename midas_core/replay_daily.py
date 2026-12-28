"""Offline daily accounting; unresolved sessions never qualify as zero returns."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from .investment_metrics import InvestmentResult, money

@dataclass(frozen=True)
class SessionResult:
    session: date
    status: str
    infrastructure: Decimal
    trade: InvestmentResult | None = None

    def __post_init__(self):
        object.__setattr__(self, "infrastructure", money(self.infrastructure))
        if type(self.session) is not date or self.infrastructure < 0:
            raise ValueError("invalid session or cost")
        if self.status not in ("closed", "idle", "unresolved"):
            raise ValueError("invalid status")
        if (self.status == "closed") != isinstance(self.trade, InvestmentResult):
            raise ValueError("closed trade evidence required only for closed status")
        if self.trade is not None and (self.trade.infrastructure != 0 or self.trade.committed <= 0):
            raise ValueError("allocate infrastructure once at session level")

    @property
    def net(self):
        if self.status == "unresolved":
            return None
        return (self.trade.net if self.trade else Decimal(0)) - self.infrastructure

def aggregate(sessions, rows):
    sessions, rows = tuple(sessions), tuple(rows)
    if not sessions or tuple(sorted(set(sessions))) != sessions or tuple(r.session for r in rows) != sessions:
        raise ValueError("exact chronological session coverage required")
    resolved = [r.net for r in rows if r.net is not None]
    complete = len(resolved) == len(rows)
    total = sum(resolved, Decimal(0))
    return {"sessions": len(rows), "closed": sum(r.status == "closed" for r in rows),
            "idle": sum(r.status == "idle" for r in rows), "unresolved": len(rows)-len(resolved),
            "resolved_subtotal": total, "net": total if complete else None,
            "mean_daily_net": total/len(rows) if complete else None,
            "activation_authorized": False}
