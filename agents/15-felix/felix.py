"""Felix deterministic administrative validation skeleton."""


def validate_order(validation_id, timestamp, order, positions, pending_order_keys,
                   risk_decision_id, rules_version="felix-v1"):
    errors = []
    required = ("order_id", "contract_id", "side", "quantity")
    if any(not order.get(name) for name in required):
        errors.append("incomplete_order")
    if not isinstance(order.get("quantity"), int) or order.get("quantity", 0) <= 0:
        errors.append("invalid_quantity")
    key = (order.get("contract_id"), order.get("side"))
    if key in set(tuple(x) for x in pending_order_keys):
        errors.append("duplicate_unresolved_order")
    if order.get("side") == "sell_to_close" and positions.get(order.get("contract_id"), 0) < order.get("quantity", 0):
        errors.append("insufficient_position")
    if not risk_decision_id:
        errors.append("missing_risk_decision")
    return {
        "id": validation_id, "agent": "Felix", "type": "validation",
        "timestamp": timestamp, "rules_version": rules_version,
        "input_ids": [item for item in (order.get("order_id"), risk_decision_id) if item],
        "order_id": order.get("order_id"), "valid": not errors, "errors": errors,
        "paper_only": True,
    }

