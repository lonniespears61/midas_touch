"""Causal fixed-baseline replay; research only."""
from datetime import time, timedelta
from decimal import Decimal
from .zero_dte_replay import NY, aware, cashflow, maximum_expiration_loss, replay_trade
from .option_candidates import structure, Exposure, admit
from .investment_metrics import money

class EntryRejected(ValueError): pass
class ExitUnresolved(ValueError): pass

STRATEGIES=("bull_put","bear_call","bull_call","bear_put","iron_condor","iron_butterfly")

def baseline_trade(name, book, spot, spot_at, listed_strikes, session_open, session_close, *, authorized, buying_power, existing, pending, fees, execution_cost, infrastructure=0):
    """One candidate per session; caller supplies point-in-time listed strikes and spot."""
    for t in (spot_at,session_open,session_close): aware(t)
    day=session_open.astimezone(NY).date()
    entry=session_open.astimezone(NY).replace(hour=10,minute=30,second=0,microsecond=0)
    exit=min(entry.replace(hour=15,minute=0),session_close-timedelta(minutes=30))
    age=timedelta(minutes=1)
    if not session_open<=entry<exit<session_close or not entry-age<=spot_at<=entry:
        raise ValueError("invalid session or stale/future spot")
    s=money(spot)
    strikes={money(k) for k in listed_strikes}
    if s<=0 or not strikes or min(strikes)<=0: raise ValueError("invalid strike universe")
    center=min(strikes,key=lambda k:(abs(k-s),k))
    legs=structure(name,day,center,1,2)
    if any(l.contract.strike not in strikes for l in legs): raise EntryRejected("missing listed strike")
    try:
        opening=cashflow(book,legs,entry,age)
    except ValueError as exc:
        raise EntryRejected(str(exc)) from exc
    if name in ("bull_call","bear_put") and opening>=0 or name not in ("bull_call","bear_put") and opening<=0:
        raise EntryRejected("wrong premium direction")
    costs=money(fees)+money(execution_cost)
    if min(money(fees),money(execution_cost),money(infrastructure))<0: raise ValueError("negative cost")
    risk=maximum_expiration_loss(legs,opening)+costs
    committed=max(risk,-opening+costs)
    reasons=admit(authorized,existing,pending,Exposure(committed,risk),buying_power)
    if reasons: raise EntryRejected("capital rejected: "+",".join(reasons))
    try:
        return replay_trade(book,legs,entry,exit,session_open=session_open,session_close=session_close,max_age=age,committed=committed,fees=fees,execution_cost=execution_cost,infrastructure=infrastructure)
    except ValueError as exc:
        raise ExitUnresolved(str(exc)) from exc
