"""Position monitoring evidence for Trader Joe, independent of order submission."""
from midas_core.position_value import liquidation_evidence


def observe_positions(positions, now_ms, read_quote, read_costs):
    """Return evidence or explicit unavailable status for every position.

    Readers must be account-scoped and read-only. Costs must cover the exact
    available quantity, including allocated entry expenses.
    """
    results = []
    for position in positions:
        identity = {"paper_account_id": position.get("paper_account_id"),
                    "contract_id": position.get("contract_id")}
        try:
            quote = read_quote(position["contract_id"])
            costs = read_costs(position)
            evidence = liquidation_evidence(
                position, quote, now_ms,
                acquisition_total=costs["acquisition_total"],
                closing_cost=costs["closing_cost"])
        except Exception as exc:
            results.append({**identity, "status": "unavailable",
                            "error_type": type(exc).__name__,
                            "order_authorized": False})
        else:
            results.append({**evidence, "status": "valued"})
    return results
