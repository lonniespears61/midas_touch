"""Review reconciled paper trade episodes without changing rules or orders."""
from datetime import datetime
from decimal import Decimal
from midas_core.paper_fill_report import closed_session


def review(inventory, *, session, provenance, settlement, operating):
    """A trade is a flat-to-flat episode per contract, not an order or a fill.

    Use the existing verified daily settlement as authority. Keep overhead and
    fees on unfilled orders in daily accounting; never attribute them arbitrarily.
    """
    daily = closed_session(inventory, session=session, provenance=provenance,
                           settlement=settlement, operating=operating)
    result = {"session": session, "provenance": provenance, "daily": daily,
              "status": "provisional", "trades": [], "wins": None, "losses": None,
              "breakeven": None, "unattributed_order_costs": None}
    if daily["status"] != "final":
        return result
    fees = settlement["all_in_order_fees"]
    groups = {}
    # Cumulative fills with tied timestamps cannot establish intracontract order.
    seen = set()
    for fill in inventory["fills"]:
        stamp = datetime.fromisoformat(fill["filled_time"])
        key = (fill["contract"], stamp)
        if key in seen:
            result["pending_reason"] = "ambiguous fill sequence"
            return result
        seen.add(key)
        groups.setdefault(fill["contract"], []).append((stamp, fill))
    completed = []
    for contract, events in sorted(groups.items()):
        quantity = 0
        episode = []
        gross = Decimal(0)
        costs = Decimal(0)
        for stamp, fill in sorted(events, key=lambda pair: pair[0]):
            side = fill["side"]
            signed = fill["quantity"] if side == "buy_to_open" else -fill["quantity"]
            quantity += signed
            gross -= Decimal(signed) * Decimal(fill["price"]) * 100
            costs += Decimal(str(fees[fill["client_id"]]))
            episode.append(fill)
            if quantity < 0:
                result["pending_reason"] = "unmatched exit"
                return result
            if quantity == 0:
                net = gross - costs
                completed.append({
                    "trade_id": episode[0]["client_id"],
                    "contract": contract,
                    "entry_at": episode[0]["filled_time"], "exit_at": fill["filled_time"],
                    "entry_fills": [f["client_id"] for f in episode if f["side"] == "buy_to_open"],
                    "exit_fills": [f["client_id"] for f in episode if f["side"] == "sell_to_close"],
                    "decision_ids": sorted({f["approval"]["joe_decision_id"] for f in episode
                                            if f["approval"].get("joe_decision_id")}),
                    "prediction_ids": sorted({p for f in episode for p in f["approval"].get("prediction_ids", [])}),
                    "gross_pnl": str(gross), "verified_order_fees": str(costs),
                    "net_before_operating_costs": str(net),
                    "outcome": "win" if net > 0 else "loss" if net < 0 else "breakeven"})
                episode, gross, costs = [], Decimal(0), Decimal(0)
        if quantity:
            result["pending_reason"] = "open position"
            return result
    total = sum((Decimal(t["verified_order_fees"]) for t in completed), Decimal(0))
    unattributed = Decimal(daily["actual_order_costs"]) - total
    if unattributed < 0 or sum((Decimal(t["gross_pnl"]) for t in completed), Decimal(0)) != Decimal(daily["gross_realized_pnl"]):
        result["pending_reason"] = "trade totals do not reconcile"
        return result
    result.update(status="final", trades=completed,
                  wins=sum(t["outcome"] == "win" for t in completed),
                  losses=sum(t["outcome"] == "loss" for t in completed),
                  breakeven=sum(t["outcome"] == "breakeven" for t in completed),
                  unattributed_order_costs=str(unattributed))
    return result
