"""Felix deterministic administrative validation. Paper only."""
from midas_core.orders import order_fingerprint

ALLOWED_SIDES={"buy_to_open","sell_to_close"}
ALLOWED_TYPES={"limit"}
ALLOWED_TIF={"day"}

def validate_order(validation_id,timestamp,order,positions,pending_order_keys,
                   risk_decision,rules_version="felix-v2-bound"):
    errors=[]
    try: fingerprint=order_fingerprint(order)
    except ValueError:
        fingerprint=None; errors.append("incomplete_order")
    if not isinstance(order.get("quantity"),int) or order.get("quantity",0)<=0: errors.append("invalid_quantity")
    if order.get("side") not in ALLOWED_SIDES: errors.append("invalid_side")
    if order.get("order_type") not in ALLOWED_TYPES or order.get("limit_price") is None: errors.append("limit_order_required")
    if order.get("time_in_force") not in ALLOWED_TIF: errors.append("invalid_time_in_force")
    key=(order.get("contract_id"),order.get("side"))
    if key in set(tuple(x) for x in pending_order_keys): errors.append("duplicate_unresolved_order")
    if order.get("side")=="sell_to_close" and positions.get(order.get("contract_id"),0)<order.get("quantity",0): errors.append("insufficient_position")
    if not risk_decision or not risk_decision.get("approved"): errors.append("missing_or_rejected_risk_decision")
    elif risk_decision.get("order_id")!=order.get("order_id") or risk_decision.get("order_fingerprint")!=fingerprint:
        errors.append("risk_decision_order_mismatch")
    return {"id":validation_id,"agent":"Felix","type":"validation","timestamp":timestamp,
            "rules_version":rules_version,"input_ids":[x for x in (order.get("order_id"),risk_decision.get("id") if risk_decision else None) if x],
            "order_id":order.get("order_id"),"order_fingerprint":fingerprint,
            "valid":not errors,"errors":sorted(set(errors)),"paper_only":True}
