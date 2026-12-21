"""Standalone SPY displayed top-of-book measurement; no broker or trading I/O."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction


# Match the existing quote freshness convention; not a calibrated horizon.
MAX_QUOTE_AGE_MS = 5_000


@dataclass(frozen=True)
class Quote:
    symbol: str
    asset_class: str
    feed: str
    bid: str
    ask: str
    bid_size: int
    ask_size: int
    size_unit: str
    quote_timestamp_ms: int
    received_ms: int
    delay_minutes: int
    timestamp_kind: str


@dataclass(frozen=True)
class Assessment:
    quote: Quote
    decision_ms: int
    status: str
    imbalance: float | None = None
    age_ms: int | None = None

    @property
    def accepted(self):
        return self.status == "valid"


def positive_integer(value):
    return type(value) is int and value > 0


def imbalance(bid_size, ask_size):
    """Signed displayed-size ratio; equal queues = 0, bid-heavy = positive."""
    if not positive_integer(bid_size) or not positive_integer(ask_size):
        raise ValueError("Both displayed sizes must be positive integer shares")
    return float(Fraction(bid_size - ask_size, bid_size + ask_size))


def assess(quote, decision_ms):
    """Validate normalized input at decision time; never infer missing evidence."""
    def reject(reason, age=None):
        return Assessment(quote, decision_ms, reason, age_ms=age)

    if quote.symbol != "SPY" or quote.asset_class != "US_ETF":
        return reject("instrument_mismatch")
    if not isinstance(quote.feed, str) or not quote.feed.strip():
        return reject("unknown_feed")
    if type(quote.delay_minutes) is not int or quote.delay_minutes < 0:
        return reject("unknown_delay")
    if quote.delay_minutes > 0:
        return reject("delayed")
    if quote.timestamp_kind != "quote_event":
        return reject("unknown_quote_timestamp")
    if not all(positive_integer(t) for t in (
            quote.quote_timestamp_ms, quote.received_ms, decision_ms)):
        return reject("invalid_timestamp")
    if not quote.quote_timestamp_ms <= quote.received_ms <= decision_ms:
        return reject("invalid_time_order")
    age = decision_ms - quote.quote_timestamp_ms
    if age > MAX_QUOTE_AGE_MS:
        return reject("stale", age)
    try:
        bid, ask = Decimal(str(quote.bid)), Decimal(str(quote.ask))
        if not (bid.is_finite() and ask.is_finite() and 0 < bid <= ask):
            return reject("invalid_or_crossed_prices", age)
    except (InvalidOperation, ValueError):
        return reject("invalid_or_crossed_prices", age)
    if quote.size_unit != "shares":
        return reject("unknown_size_unit", age)
    try:
        value = imbalance(quote.bid_size, quote.ask_size)
    except ValueError:
        return reject("invalid_sizes", age)
    return Assessment(quote, decision_ms, "valid", value, age)
