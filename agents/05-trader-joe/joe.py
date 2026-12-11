"""Trader Joe traceable decision and order-intent records. Paper only."""
from midas_core.orders import order_fingerprint
from datetime import datetime
ACTIONS={"enter","hold","exit","reverse","do_nothing"}

def record_decision(decision_id,timestamp,action,reason,rules_version,
                    carnac_prediction_ids=(),jones_observation_ids=(),symbol=None, *, position_review_id=None, position_evidence=None):
    if action not in ACTIONS: raise ValueError("unknown Joe action")
    if not isinstance(reason,str) or not reason.strip(): raise ValueError("Joe decision requires a reason")
    inputs=list(carnac_prediction_ids)+list(jones_observation_ids)
    if position_review_id is not None:
        if action != "exit" or not isinstance(position_review_id, str) or not position_review_id.strip():
            raise ValueError("Independent position review authorizes exits only")
        if not isinstance(position_evidence, dict) or position_evidence.get("paper_only") is not True:
            raise ValueError("Independent exit requires paper position evidence")
        if position_evidence.get("review_id") != position_review_id:
            raise ValueError("Position review identity mismatch")
        for field in ("paper_account_id", "contract_id"):
            if not isinstance(position_evidence.get(field), str) or not position_evidence[field].strip():
                raise ValueError("Missing position identity")
        available = position_evidence.get("available_quantity")
        if type(available) is not int or available <= 0:
            raise ValueError("No available closing quantity")
        inputs.append(position_review_id)
    elif action!="do_nothing" and (not carnac_prediction_ids or not jones_observation_ids):
        raise ValueError("actionable decisions require both Carnac and Jones inputs")
    decision = {"id":decision_id,"agent":"Trader Joe","type":"decision","timestamp":timestamp,
            "rules_version":rules_version,"input_ids":inputs,"action":action,"reason":reason.strip(),
            "symbol":symbol,"paper_only":True}
    if position_review_id is not None:
        decision["exit_evidence"] = {key: position_evidence[key] for key in ("review_id", "paper_account_id", "contract_id", "available_quantity")}
    return decision

def create_order_intent(order,joe_decision, *, suspension=None):
    if joe_decision.get("action") not in {"enter","exit","reverse"}: raise ValueError("decision does not authorize an order")
    if not joe_decision.get("paper_only"): raise ValueError("Joe order intents are paper only")
    if joe_decision["action"] == "exit" and order.get("side") != "sell_to_close":
        raise ValueError("Exit decisions require sell_to_close")
    evidence = joe_decision.get("exit_evidence")
    if evidence is not None:
        if joe_decision["action"] != "exit" or any(order.get(key) != evidence[key] for key in ("paper_account_id", "contract_id")):
            raise ValueError("Exit order does not match reviewed position")
        quantity = order.get("quantity")
        if type(quantity) is not int or not 0 < quantity <= evidence["available_quantity"]:
            raise ValueError("Exit exceeds available closing quantity")
    if suspension is not None and order.get("side") != "sell_to_close":
        blocked = suspension.entry_block_reason(datetime.fromisoformat(joe_decision["timestamp"]))
        if blocked:
            raise ValueError(blocked)
    material={**order,"paper_only":True,"joe_decision_id":joe_decision["id"]}
    if evidence is not None:
        material["position_review_id"] = evidence["review_id"]
    material["order_fingerprint"]=order_fingerprint(material)
    return material
