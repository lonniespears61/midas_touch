"""Private admitted market inventory shared by collection, equity learning and news."""
import json
import os
from pathlib import Path
from datetime import timedelta
from midas_core.equity_learning_sessions import equity_windows
from midas_core.session_calendar import ET


def read(path):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data.get('markets'),list) or not 1<=len(data['markets'])<=1000:
        raise ValueError('Invalid bounded market inventory')
    return data


def publish(path,markets,now):
    """Never remove admitted equities just because eligibility later changes."""
    path=Path(path)
    data=read(path) if path.exists() else {'markets':[]}
    existing={(m['category'],m['instrument']):m for m in data['markets']}
    for market in markets:
        key=market['category'],market['instrument']
        if key[0] not in ('US_ETF','US_STOCK'):
            continue
        if key not in existing:
            existing[key]=dict(market,admitted_at=now.isoformat())
    data.update(markets=list(existing.values()),updated_at=now.isoformat())
    temp=path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(temp,path)
    return data


def active_markets(data,now):
    return [m for m in data['markets'] if any(start<=now<end+timedelta(minutes=20)
            for start,end,_ in equity_windows(now.astimezone(ET).date(),m.get('session_policy')).values())]


def final_close(data,day):
    windows=[end for m in data['markets'] for _,end,_ in equity_windows(day,m.get('session_policy')).values()]
    return max(windows) if windows else None
