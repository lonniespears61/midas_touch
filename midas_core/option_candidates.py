"""Offline candidate structures and conservative capital admission."""
from dataclasses import dataclass
from decimal import Decimal
from .investment_metrics import money
from .zero_dte_replay import Contract, Leg

def structure(name, expiration, center, width, gap=0):
    c,w,g=map(money,(center,width,gap))
    if w<=0 or g<0 or c-w-g<=0:
        raise ValueError("invalid strikes")
    def leg(k,r,q): return Leg(Contract(expiration,k,r),q)
    if name=="bull_put": return (leg(c-w,"P",1),leg(c,"P",-1))
    if name=="bear_call": return (leg(c,"C",-1),leg(c+w,"C",1))
    if name=="bull_call": return (leg(c,"C",1),leg(c+w,"C",-1))
    if name=="bear_put": return (leg(c,"P",1),leg(c-w,"P",-1))
    if name=="iron_butterfly": return (leg(c-w,"P",1),leg(c,"P",-1),leg(c,"C",-1),leg(c+w,"C",1))
    if name=="iron_condor" and g>0: return (leg(c-g-w,"P",1),leg(c-g,"P",-1),leg(c+g,"C",-1),leg(c+g+w,"C",1))
    raise ValueError("unknown strategy or invalid condor gap")

@dataclass(frozen=True)
class Exposure:
    committed: Decimal
    risk: Decimal
    def __post_init__(self):
        for k in ("committed","risk"):
            object.__setattr__(self,k,money(getattr(self,k)))
        if self.risk<0 or self.committed<self.risk:
            raise ValueError("invalid conservative exposure")

def admit(authorized, existing, pending, proposed, buying_power):
    """Research-only check; inputs include costs and full pending reservations."""
    a,b=map(money,(authorized,buying_power))
    if a<=0 or b<0 or proposed.committed<=0:
        raise ValueError("invalid capital")
    all_open=tuple(existing)+tuple(pending)
    reasons=[]
    if proposed.committed>a*Decimal(".20"): reasons.append("per_trade")
    if sum(x.risk for x in all_open)+proposed.risk>a*Decimal(".30"): reasons.append("aggregate_risk")
    if sum(x.committed for x in all_open)+proposed.committed>a: reasons.append("available_capital")
    if proposed.committed>b: reasons.append("buying_power")
    return tuple(reasons)
