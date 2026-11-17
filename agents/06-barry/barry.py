"""Barry deterministic paper-execution skeleton."""


def execute_paper(execution_id, timestamp, order, validation, risk_decision,
                  fill_price=None, rules_version="barry-v1", seen_order_ids=()):
    if order["order_id"] in set(seen_order_ids):
        raise ValueError("unresolved order cannot be submitted twice")
    if not validation.get("valid"):
        raise ValueError("Felix validation is required")
    if not risk_decision.get("approved"):
        raise ValueError("Warren approval is required")
    status = "filled" if fill_price is not None else "submitted"
    return {
        "id": execution_id, "agent": "Barry", "type": "execution",
        "timestamp": timestamp, "rules_version": rules_version,
        "input_ids": [order["order_id"], validation["id"], risk_decision["id"]],
        "order_id": order["order_id"], "status": status,
        "fill_price": fill_price, "mode": "paper", "paper_only": True,
    }

