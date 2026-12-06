"""Capture current quotes separately from completed underlying candles."""
from datetime import datetime, timezone
from midas_core.market_archive import minute
from midas_core.archive_quote_validation import filter_quotes

def capture_quotes(archive, timestamp, contracts, verified, read_quotes, *, now=None):
    now = now or datetime.now(timezone.utc)
    ts = minute(timestamp)
    if ts != now.astimezone(timezone.utc).replace(second=0,microsecond=0).isoformat():
        raise ValueError("Live capture must target current minute")
    contracts = tuple(sorted(set(contracts)))
    result = read_quotes(contracts)
    quotes = filter_quotes(result["quotes"], ts)
    complete = archive.record(ts,None,quotes,contracts,
                              universe_verified=verified is True,now=now,pending_capture=True)
    return {"minute":ts,"expected_contracts":contracts,"universe_verified":verified is True,
            "missing":sorted(set(contracts)-quotes.keys()),"complete":complete}

def finalize_candle(archive, capture, candle, *, now=None):
    now = now or datetime.now(timezone.utc)
    ts = minute(capture["minute"])
    if ts >= now.astimezone(timezone.utc).replace(second=0,microsecond=0).isoformat():
        raise ValueError("Candle is not closed")
    if minute(candle["timestamp"]) != ts:
        raise ValueError("Candle minute mismatch")
    return archive.record(ts,candle,{},capture["expected_contracts"],
                          universe_verified=capture["universe_verified"],now=now)
