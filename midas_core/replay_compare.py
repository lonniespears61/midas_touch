"""Independent candidate portfolios, never simultaneous orders."""
from .baseline_replay import STRATEGIES, baseline_trade, EntryRejected, ExitUnresolved
from .replay_daily import SessionResult, aggregate
from .zero_dte_replay import NY

def compare(sessions, inputs):
    sessions, inputs=tuple(sessions),tuple(inputs)
    if len(sessions)!=len(inputs):
        raise ValueError("missing session inputs")
    results={name:[] for name in STRATEGIES}
    for day, item in zip(sessions,inputs):
        if item["session_open"].astimezone(NY).date()!=day:
            raise ValueError("session mismatch")
        args=dict(item)
        cost=args.pop("infrastructure")
        for name in STRATEGIES:
            try:
                trade=baseline_trade(name,**args)
                row=SessionResult(day,"closed",cost,trade)
            except EntryRejected:
                row=SessionResult(day,"idle",cost)
            except ExitUnresolved:
                row=SessionResult(day,"unresolved",cost)
            results[name].append(row)
    return {name:aggregate(sessions,rows) for name,rows in results.items()}
