"""Validate provider-discovered contracts; never infer missing strikes."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

def discover_contracts(timestamp, fetch_chain, acquire):
    day=datetime.fromisoformat(timestamp).astimezone(ZoneInfo("America/New_York")).date()
    expiry=day.strftime("%y%m%d")
    if not acquire():
        return (),False
    response=fetch_chain(day.isoformat())
    if not isinstance(response,dict) or not isinstance(response.get("symbols"),list):
        return (),False
    symbols=set()
    valid=True
    for symbol in response["symbols"]:
        if not isinstance(symbol,str) or not re.fullmatch(r"SPY"+expiry+r"[CP]\d{8}",symbol):
            valid=False
            continue
        symbols.add(symbol)
    verified=(valid and response.get("complete") is True
              and any(s[9]=="C" for s in symbols)
              and any(s[9]=="P" for s in symbols))
    return tuple(sorted(symbols)),verified
