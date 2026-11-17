"""Paper-only option outcome math using actual quoted/fill prices."""


def option_trade_outcome(entry, exit_quote, contracts=1, multiplier=100,
                         fees=0.0, slippage=0.0):
    """Calculate executable paper P/L; never infer option price from stock movement."""
    if contracts <= 0 or multiplier <= 0:
        raise ValueError("contracts and multiplier must be positive")
    required = ("bid", "ask", "timestamp")
    if any(entry.get(x) is None for x in required) or any(exit_quote.get(x) is None for x in required):
        return {"complete": False, "reason": "actual_option_quote_unavailable"}
    entry_ask, exit_bid = float(entry["ask"]), float(exit_quote["bid"])
    if entry_ask < 0 or exit_bid < 0 or float(fees) < 0 or float(slippage) < 0:
        raise ValueError("prices and costs cannot be negative")
    gross = (exit_bid-entry_ask)*contracts*multiplier
    net = gross-float(fees)-float(slippage)
    return {"complete": True, "entry_timestamp": entry["timestamp"],
            "exit_timestamp": exit_quote["timestamp"], "entry_price": entry_ask,
            "exit_price": exit_bid, "contracts": contracts, "gross_pnl": round(gross,2),
            "fees": round(float(fees),2), "slippage": round(float(slippage),2),
            "true_net": round(net,2), "pricing_basis":"entry ask / exit bid"}
