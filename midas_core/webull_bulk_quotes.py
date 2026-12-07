"""Read-only bulk option snapshots; caller supplies shared rate limiter."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re

def read_bulk_quotes(fetch, symbols, *, acquire, max_requests=25):
    """fetch accepts comma-separated symbols; acquire enforces shared API budget.
    No individual fallback or retry. Return explicit missing contracts.
    """
    symbols = sorted(set(symbols))
    if any(not re.fullmatch(r"SPY\d{6}[CP]\d{8}", s) for s in symbols):
        raise ValueError("Expected canonical SPY option symbols")
    if not 1 <= max_requests <= 300:
        raise ValueError("Invalid request budget")
    quotes, failures = {}, []
    requests = 0
    for offset in range(0, len(symbols), 20):
        if requests >= max_requests:
            break
        batch = symbols[offset:offset+20]
        if not acquire():
            break
        requests += 1
        try:
            rows = fetch(",".join(batch))
            if not isinstance(rows, list):
                raise ValueError("Unexpected snapshot response")
            seen = set()
            parsed = {}
            for row in rows:
                symbol = row["symbol"]
                if symbol not in batch or symbol in seen:
                    raise ValueError("Unexpected or duplicate symbol")
                seen.add(symbol)
                try:
                    bid, ask = Decimal(str(row.get("bid"))), Decimal(str(row.get("ask")))
                    stamp = row.get("quote_time")
                    if not (bid.is_finite() and ask.is_finite() and 0 <= bid <= ask and type(stamp) is int and stamp > 0):
                        continue
                    parsed[symbol] = dict(bid=str(bid), ask=str(ask),
                        quote_timestamp=datetime.fromtimestamp(stamp/1000, timezone.utc).isoformat(),
                        last=row.get("price"), volume=row.get("volume"),
                        last_trade_time=row.get("last_trade_time"),
                        delay_minutes=row.get("delay_minutes"),
                        expiration=symbol[3:9], right=symbol[9],
                        strike=str(Decimal(symbol[10:])/1000),
                        received_at=datetime.now(timezone.utc).isoformat())
                except (InvalidOperation, ValueError, OverflowError, OSError):
                    continue
            quotes.update(parsed)
        except Exception as exc:
            failures.append(type(exc).__name__)
            break
    return dict(quotes=quotes, missing=sorted(set(symbols)-quotes.keys()),
                requests=requests, failures=failures)
