"""Verify the exact Webull PaperTrade option quote used for an order."""
from decimal import Decimal, InvalidOperation
from time import time_ns


def displayed_size(value):
    """Return an explicitly supplied nonnegative whole-contract count or None."""
    if isinstance(value, bool) or not isinstance(value, (int, str, float, Decimal)):
        return None
    try:
        size = Decimal(str(value))
        if size.is_finite() and size >= 0 and size == size.to_integral_value():
            return int(size)
    except (InvalidOperation, ValueError, OverflowError):
        pass
    return None


from midas_core.webull_paper import paper_request


MAX_QUOTE_AGE_MS = 5_000


def read_option_quote(client, contract):
    from webull.data.quotes.option_market_data import OptionMarketData

    symbol = contract.replace(" ", "")
    api = OptionMarketData(client.account_v2.client)
    rows = paper_request("option snapshot", api.get_option_snapshot, symbol, "US_OPTION")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Missing unique option snapshot")
    row = rows[0]
    if row.get("symbol") != symbol:
        raise ValueError("Option snapshot contract mismatch")
    return {**{key: row.get(key) for key in ("symbol", "delay_minutes", "quote_time", "bid", "ask")},
            "bid_size": displayed_size(row.get("bid_size")),
            "ask_size": displayed_size(row.get("ask_size"))}


def quote_status(quote, now_ms=None):
    delay = quote["delay_minutes"]
    if type(delay) is not int or delay < 0:
        return "unknown delay"
    if delay > 0:
        return "delayed"
    now_ms = time_ns() // 1_000_000 if now_ms is None else now_ms
    stamp = quote["quote_time"]
    if type(stamp) is not int or not 0 <= now_ms - stamp <= MAX_QUOTE_AGE_MS:
        return "stale or invalid quote time"
    try:
        bid, ask = (Decimal(str(quote[key])) for key in ("bid", "ask"))
        if bid.is_finite() and ask.is_finite() and 0 < bid <= ask:
            return "fresh"
    except InvalidOperation:
        pass
    return "invalid bid or ask"
