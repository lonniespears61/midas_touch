"""Offline 0DTE replay primitives. No broker or network access."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from .investment_metrics import money, InvestmentResult

NY = ZoneInfo("America/New_York")

def aware(t):
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("aware timestamp required")
    return t

@dataclass(frozen=True)
class Contract:
    expiration: date
    strike: Decimal
    right: str
    def __post_init__(self):
        object.__setattr__(self, "strike", money(self.strike))
        if type(self.expiration) is not date or self.strike <= 0 or self.right not in ("C","P"):
            raise ValueError("invalid contract")

@dataclass(frozen=True)
class Quote:
    contract: Contract
    timestamp: datetime
    bid: Decimal
    ask: Decimal
    bid_size: int
    ask_size: int
    def __post_init__(self):
        aware(self.timestamp)
        for name in ("bid","ask"):
            object.__setattr__(self,name,money(getattr(self,name)))
        if self.bid < 0 or self.ask <= 0 or self.ask < self.bid or any(type(x) is not int or x < 0 for x in (self.bid_size,self.ask_size)):
            raise ValueError("invalid quote")

@dataclass(frozen=True)
class Leg:
    contract: Contract
    quantity: int  # positive long, negative short
    def __post_init__(self):
        if type(self.quantity) is not int or not self.quantity:
            raise ValueError("invalid quantity")

class QuoteBook:
    def __init__(self, quotes):
        self._quotes = {}
        for q in quotes:
            self._quotes.setdefault(q.contract, []).append(q)
        for series in self._quotes.values():
            series.sort(key=lambda q:q.timestamp)
            if any(a.timestamp == b.timestamp for a,b in zip(series,series[1:])):
                raise ValueError("ambiguous quote timestamp")
    def snapshot(self, contract, at, max_age):
        aware(at)
        if not isinstance(max_age,timedelta) or max_age <= timedelta(0):
            raise ValueError("positive quote age required")
        if contract.expiration != at.astimezone(NY).date():
            raise ValueError("not same-day expiration")
        q = next((q for q in reversed(self._quotes.get(contract,())) if q.timestamp <= at),None)
        if q is None or at-q.timestamp > max_age or q.timestamp.astimezone(NY).date()!=contract.expiration:
            raise ValueError("missing or stale quote")
        return q

def cashflow(book, legs, at, max_age, closing=False):
    legs=tuple(legs)
    if not legs or len({l.contract for l in legs}) != len(legs):
        raise ValueError("empty or duplicate legs")
    total=Decimal(0)
    for leg in legs:
        q=book.snapshot(leg.contract,at,max_age)
        qty=leg.quantity*(-1 if closing else 1)
        price,size=(q.ask,q.ask_size) if qty>0 else (q.bid,q.bid_size)
        if size<abs(qty) or price<=0:
            raise ValueError("insufficient executable quote")
        total-=qty*price*100
    return total

def maximum_expiration_loss(legs, entry_cash):
    """Bounded expiration payoff only; excludes assignment and execution risk."""
    legs=tuple(legs)
    if not legs or len({l.contract.expiration for l in legs})!=1:
        raise ValueError("same expiration required")
    if sum(l.quantity for l in legs if l.contract.right=="C")<0:
        raise ValueError("unbounded upside loss")
    points={Decimal(0),*(l.contract.strike for l in legs)}
    def payoff(s):
        return money(entry_cash)+100*sum(l.quantity*max(Decimal(0),s-l.contract.strike if l.contract.right=="C" else l.contract.strike-s) for l in legs)
    return max(Decimal(0),-min(map(payoff,points)))

def replay_trade(book, legs, entry, exit, *, session_open, session_close, max_age, committed, fees, infrastructure=0, execution_cost=0):
    """One fully closed simulated trade; no expiration settlement assumptions."""
    for t in (entry,exit,session_open,session_close):
        aware(t)
    if not session_open<=entry<exit<session_close or len({t.astimezone(NY).date() for t in (entry,exit,session_open,session_close)})!=1:
        raise ValueError("outside supplied session")
    legs=tuple(legs)
    opening=cashflow(book,legs,entry,max_age)
    risk=maximum_expiration_loss(legs,opening)
    if money(committed)<risk+money(fees)+money(execution_cost):
        raise ValueError("insufficient committed capital")
    closing=cashflow(book,legs,exit,max_age,closing=True)
    return InvestmentResult(committed,risk,opening+closing,fees,infrastructure,execution_cost)

def chronological_split(sessions, development_count):
    sessions=tuple(sessions)
    if any(type(d) is not date for d in sessions) or tuple(sorted(set(sessions)))!=sessions or type(development_count) is not int or not 0<development_count<len(sessions):
        raise ValueError("invalid chronological split")
    return sessions[:development_count],sessions[development_count:]
