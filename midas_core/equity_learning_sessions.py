"""Verified same-day US equity learning windows, not execution permissions."""
from datetime import datetime,time
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET,session_hours


def _clock(value, day):
    t=time.fromisoformat(value)
    if t.tzinfo is not None or t.second or t.microsecond:
        raise ValueError('Expected minute-aligned Eastern wall clock')
    return utc(datetime.combine(day,t,ET))


def equity_windows(day, policy=None):
    """Regular XNYS bounds plus explicitly verified provider extended hours.

    Policy supplies normal-day premarket_open/afterhours_close and source
    labels. Special exchange sessions require explicit date-specific policy;
    missing coverage does not imply availability. Only same-day sessions.
    """
    bounds=session_hours(day)
    if bounds is None:
        return {}
    opening,closing=map(utc,bounds)
    windows={'regular':(opening,closing,(None,'RTH'))}
    if policy is None:
        return windows
    if not isinstance(policy,dict):
        raise ValueError('Expected verified extended-hours policy')
    ordinary=(bounds[0].time(),bounds[1].time())==(time(9,30),time(16))
    selected=policy.get('special_dates',{}).get(day.isoformat(),policy if ordinary else {})
    for kind,field,codes in (('premarket','premarket_open','premarket_codes'),
                             ('afterhours','afterhours_close','afterhours_codes')):
        if field not in selected:
            continue
        labels=selected.get(codes)
        if (not isinstance(labels,list) or not labels or
                any(x is not None and (not isinstance(x,str) or not x or x=='RTH') for x in labels)):
            raise ValueError('Explicit verified extended session labels required')
        edge=_clock(selected[field],day)
        start,end=(edge,opening) if kind=='premarket' else (closing,edge)
        if start>=end:
            raise ValueError('Invalid extended session boundary')
        windows[kind]=(start,end,tuple(labels))
    return windows


def window_for_close(end, label, policy=None):
    end=utc(end)
    for kind,(start,close,labels) in equity_windows(end.astimezone(ET).date(),policy).items():
        if start<end<=close and label in labels:
            return kind
    return None
