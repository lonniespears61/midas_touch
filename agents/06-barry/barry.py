"""Barry deterministic paper execution with exact approval binding."""
from midas_core.orders import order_fingerprint

def execute_paper(execution_id,timestamp,order,validation,risk_decision,
                  fill_price=None,rules_version="barry-v2-bound",seen_order_ids=()):
    if not order.get("paper_only",True): raise ValueError("Barry accepts paper orders only")
    if order["order_id"] in set(seen_order_ids): raise ValueError("unresolved order cannot be submitted twice")
    fingerprint=order_fingerprint(order)
    if not validation.get("valid"): raise ValueError("Felix validation is required")
    if not risk_decision.get("approved"): raise ValueError("Warren approval is required")
    for label,record in (("Felix",validation),("Warren",risk_decision)):
        if record.get("order_id")!=order["order_id"] or record.get("order_fingerprint")!=fingerprint:
            raise ValueError(f"{label} approval does not belong to this exact order")
    if fill_price is not None and float(fill_price)<0: raise ValueError("fill price cannot be negative")
    return {"id":execution_id,"agent":"Barry","type":"execution","timestamp":timestamp,
            "rules_version":rules_version,"input_ids":[order["order_id"],validation["id"],risk_decision["id"]],
            "order_id":order["order_id"],"order_fingerprint":fingerprint,
            "status":"filled" if fill_price is not None else "submitted","fill_price":fill_price,
            "mode":"paper","paper_only":True}
