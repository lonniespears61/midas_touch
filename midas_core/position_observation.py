"""Position monitoring evidence for Trader Joe, independent of order submission."""
from time import time_ns

from midas_core.option_quotes import quote_status
from midas_core.position_value import liquidation_evidence


def observe_positions(positions, now_ms, read_quote, read_costs=None):
    """Return evidence or explicit unavailable status for every position.

    Readers must be account-scoped and read-only. Costs must cover the exact
    available quantity, including allocated entry expenses. Without a verified
    cost reader, retain the quote evidence and leave net valuation unavailable.
    Pass now_ms=None to check freshness at receipt of each quote.
    """
    results = []
    for position in positions:
        identity = {"paper_account_id": position.get("paper_account_id"),
                    "contract_id": position.get("contract_id")}
        observation = {**identity, "status": "unavailable", "order_authorized": False}
        if not identity["contract_id"]:
            observation["quote_status"] = "unverified contract"
            results.append(observation)
            continue
        try:
            quote = read_quote(position["contract_id"])
            checked_ms = time_ns() // 1_000_000 if now_ms is None else now_ms
            if quote["symbol"] != position["contract_id"]:
                raise ValueError("Quote contract mismatch")
            observation.update(quote_status=quote_status(quote, checked_ms),
                               quote_time=quote["quote_time"], delay_minutes=quote["delay_minutes"])
            if read_costs is None:
                results.append(observation)
                continue
            costs = read_costs(position)
            evidence = liquidation_evidence(
                position, quote, checked_ms,
                acquisition_total=costs["acquisition_total"],
                closing_cost=costs["closing_cost"])
        except Exception as exc:
            results.append({**observation, "error_type": type(exc).__name__})
        else:
            results.append({**evidence, "status": "valued"})
    return results
