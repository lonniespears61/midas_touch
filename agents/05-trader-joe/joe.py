"""Trader Joe traceable decision and order-intent records. Paper only."""
from midas_core.orders import order_fingerprint
ACTIONS={"enter","hold","exit","reverse","do_nothing"}

def record_decision(decision_id,timestamp,action,reason,rules_version,
                    carnac_prediction_ids=(),jones_observation_ids=(),symbol=None, *, position_review_id=None):
    if action not in ACTIONS: raise ValueError("unknown Joe action")
    if not isinstance(reason,str) or not reason.strip(): raise ValueError("Joe decision requires a reason")
    inputs=list(carnac_prediction_ids)+list(jones_observation_ids)
    if position_review_id is not None:
        if action != "exit" or not isinstance(position_review_id, str) or not position_review_id.strip():
            raise ValueError("Independent position review authorizes exits only")
        inputs.append(position_review_id)
    elif action!="do_nothing" and (not carnac_prediction_ids or not jones_observation_ids):
        raise ValueError("actionable decisions require both Carnac and Jones inputs")
    return {"id":decision_id,"agent":"Trader Joe","type":"decision","timestamp":timestamp,
            "rules_version":rules_version,"input_ids":inputs,"action":action,"reason":reason.strip(),
            "symbol":symbol,"paper_only":True}

def create_order_intent(order,joe_decision):
    if joe_decision.get("action") not in {"enter","exit","reverse"}: raise ValueError("decision does not authorize an order")
    if not joe_decision.get("paper_only"): raise ValueError("Joe order intents are paper only")
    if joe_decision["action"] == "exit" and order.get("side") != "sell_to_close":
        raise ValueError("Exit decisions require sell_to_close")
    material={**order,"paper_only":True,"joe_decision_id":joe_decision["id"]}
    material["order_fingerprint"]=order_fingerprint(material)
    return material
