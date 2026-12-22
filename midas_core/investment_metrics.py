"""Research-only metrics; capital is committed investment, not account equity."""
from dataclasses import dataclass
from decimal import Decimal


def money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError('numeric amount required')
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError('finite amount required')
    return result


@dataclass(frozen=True)
class InvestmentResult:
    committed: Decimal
    maximum_loss: Decimal
    gross: Decimal
    fees: Decimal = Decimal(0)
    infrastructure: Decimal = Decimal(0)
    execution_cost: Decimal = Decimal(0)

    def __post_init__(self):
        for name in ('committed','maximum_loss','gross','fees','infrastructure','execution_cost'):
            object.__setattr__(self, name, money(getattr(self, name)))
        if min(self.committed,self.maximum_loss,self.fees,self.infrastructure,self.execution_cost) < 0:
            raise ValueError('negative capital, risk or cost')
        if self.committed == 0 and (self.maximum_loss or self.gross):
            raise ValueError('idle investment cannot have exposure or gross P&L')

    @property
    def net(self):
        return self.gross-self.fees-self.infrastructure-self.execution_cost

    @property
    def return_on_investment(self):
        return self.net/self.committed if self.committed else None

    @property
    def return_on_risk(self):
        return self.net/self.maximum_loss if self.maximum_loss else None


def permitted_units(*, unit_capital, unit_max_loss, investment_limit, risk_limit, buying_power):
    """Upper bound only; never authorizes orders. Include costs in unit limits."""
    c,r,i,l,b=map(money,(unit_capital,unit_max_loss,investment_limit,risk_limit,buying_power))
    if c<=0 or r<=0 or min(i,l,b)<0:
        raise ValueError('invalid sizing limits')
    return int(min(i//c,l//r,b//c))
