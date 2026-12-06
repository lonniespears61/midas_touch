"""Validate archive quotes against their actual source minute."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from midas_core.market_archive import minute

def eligible_quote(quote, timestamp):
    try:
        start = datetime.fromisoformat(minute(timestamp))
        stamp = datetime.fromisoformat(quote["quote_timestamp"].replace("Z","+00:00"))
        bid, ask = Decimal(str(quote["bid"])), Decimal(str(quote["ask"]))
        return (type(quote.get("delay_minutes")) is int
                and quote["delay_minutes"] == 0
                and stamp.tzinfo is not None
                and start <= stamp < start + timedelta(minutes=1)
                and bid.is_finite() and ask.is_finite() and 0 <= bid <= ask)
    except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError):
        return False

def filter_quotes(quotes, timestamp):
    return {symbol: quote for symbol, quote in quotes.items()
            if eligible_quote(quote, timestamp)}
