"""Read-only liquidation estimates for single-leg long paper options."""
from decimal import Decimal, InvalidOperation


def liquidation_evidence(position, quote, now_ms, *, acquisition_total, closing_cost):
    """Acquisition total includes entry expenses for the quantity being valued.
    Closing cost includes estimated fees and slippage, not the bid/ask spread.
    No order authorization or broker access is provided.
    """
    if position.get("paper_only") is not True:
        raise ValueError("Paper position required")
    quantity = position.get("available_quantity")
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Positive available quantity required")
    held = position.get("quantity")
    if type(held) is not int or quantity > held:
        raise ValueError("Invalid held quantity")
    if quote.get("symbol") != position.get("contract_id") or not position.get("contract_id"):
        raise ValueError("Quote contract mismatch")
    if not position.get("paper_account_id"):
        raise ValueError("Account identity required")
    # A quote is not a guaranteed execution.
    if type(now_ms) is not int:
        raise ValueError("Integer clock required")
    timestamp = quote.get("quote_time")
    if (type(timestamp) is not int or not 0 <= now_ms - timestamp <= 5000
            or type(quote.get("delay_minutes")) is not int or quote["delay_minutes"] != 0):
        raise ValueError("Stale or delayed quote")
    try:
        bid, ask, basis, costs = (Decimal(str(v)) for v in
            (quote.get("bid"), quote.get("ask"), acquisition_total, closing_cost))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Invalid valuation inputs") from exc
    if not all(v.is_finite() for v in (bid, ask, basis, costs)):
        raise ValueError("Nonfinite valuation inputs")
    if not 0 < bid <= ask or basis <= 0 or costs < 0:
        raise ValueError("Invalid valuation inputs")
    gross = bid * quantity * 100
    return {"paper_only": True, "paper_account_id": position["paper_account_id"],
            "contract_id": position["contract_id"], "quantity": quantity,
            "quote_time": timestamp, "gross_liquidation": str(gross),
            "acquisition_total": str(basis), "estimated_closing_cost": str(costs),
            "estimated_net_profit": str(gross - basis - costs),
            "order_authorized": False}
