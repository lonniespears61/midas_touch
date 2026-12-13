"""Read cumulative broker fills once per claim; never infer an actual fee or a fill."""
import json
import hashlib
import re
from datetime import datetime
from midas_core.orders import order_fingerprint
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path


def _verified_chain(account, key, client, fingerprint, terms, approval, approved_at, detail, account_id):
    """Recompute the exact Barry claim and all input links before counting a broker fill."""
    try:
        order = dict(approval["intent"],paper_account_id=account_id)
        joe, risk, felix, execution, snapshot = (approval[k] for k in
            ("joe_decision_id","risk_id","validation_id","execution_id","snapshot_id"))
        if not all(isinstance(x,str) and x.strip() for x in (joe,risk,felix,execution,snapshot)):
            return False
        if (key != joe+"/order" or risk != joe+"/risk" or felix != joe+"/validation"
                or execution != joe+"/execution" or not re.fullmatch("[a-f0-9]{64}",snapshot)
                or approval["risk_inputs"] != [joe,key] or approval["validation_inputs"] != [key,risk]
                or approval["execution_inputs"] != [key,felix,risk]
                or hashlib.sha256(order["paper_account_id"].encode()).hexdigest()!=account
                or order["execution_origin"]!="webull_paper" or order["paper_only"] is not True
                or order["snapshot_id"]!=snapshot or order["joe_decision_id"]!=joe
                or order["order_id"]!=key or order["order_fingerprint"]!=fingerprint
                or order_fingerprint(order)!=fingerprint or approval["fingerprint"]!=fingerprint
                or client!=fingerprint[:32] or detail["client_order_id"]!=client
                or not detail.get("order_id") or detail["status"] not in ("FILLED","CANCELLED","FAILED")
                or (order["contract_id"],order["side"],order["quantity"])!=terms):
            return False
        qty=Decimal(str(detail["filled_quantity"]))
        if (qty<0 or qty>terms[2] or (detail["status"]=="FILLED" and qty!=terms[2])
                or (detail["status"]=="FAILED" and qty!=0)):
            return False
        stamp=datetime.fromisoformat(approved_at)
        observed=datetime.fromisoformat(order["snapshot_at"])
        if (not stamp.tzinfo or not observed.tzinfo or approved_at!=approval["approved_at"]
                or not 0 <= (stamp-observed).total_seconds() <= 5
                or (qty and datetime.fromisoformat(detail["filled_time"])<stamp)):
            return False
        for name in ("prediction_ids","jones_ids"):
            ids=order[name]
            if (not isinstance(ids,list) or ids!=approval[name]
                    or not all(isinstance(i,str) and i.strip() for i in ids)
                    or (terms[1]=="buy_to_open" and not ids)):
                return False
        return terms[1]=="buy_to_open" or (terms[1]=="sell_to_close" and order.get("position_review_id")==snapshot)
    except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError):
        return False


def fill_inventory(journal, account_key, *, account_id=None):
    """Read one consistent journal snapshot. Output is not a net performance report."""
    path = Path(journal).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(path, uri=True)) as db:
        db.execute("BEGIN")
        rows = db.execute("""SELECT s.order_id,s.client_id,s.state,x.contract,x.side,x.quantity,
                COALESCE(t.detail,o.detail),a.metadata,c.fingerprint,a.approved_at
            FROM paper_submission_state s JOIN webull_paper_submissions c USING(account_key,order_id)
            LEFT JOIN paper_order_terms x USING(account_key,order_id)
            LEFT JOIN paper_terminal_evidence t USING(account_key,order_id)
            LEFT JOIN paper_observed_detail o USING(account_key,order_id)
            LEFT JOIN paper_approval_evidence a USING(account_key,order_id)
            WHERE s.account_key=? ORDER BY s.order_id""",(account_key,)).fetchall()
    fills, unresolved = [], []
    incomplete = []
    zero_fills = []
    broker_ids = set()
    for key,client,state,contract,side,ordered,raw,metadata,fingerprint,approved_at in rows:
        if state=="confirmed_not_placed":
            continue
        if state!="terminal":
            unresolved.append(key)
        if not raw:
            incomplete.append(key)
            continue
        d=json.loads(raw)
        approval=json.loads(metadata) if metadata else {}
        broker_id = str(d.get("order_id","")).strip()
        if (not broker_id or broker_id in broker_ids or
                not _verified_chain(account_key,key,client,fingerprint,(contract,side,ordered),approval,approved_at,d,account_id)):
            incomplete.append(key)
        broker_ids.add(broker_id)
        approval.pop("intent",None)
        qty=Decimal(str(d["filled_quantity"]))
        if not qty.is_finite() or qty<0 or qty!=qty.to_integral_value() or d["client_order_id"]!=client:
            raise ValueError("Invalid cumulative fill identity or quantity")
        if not qty:
            if state=="terminal":
                zero_fills.append(dict(client_id=client,approved_at=approved_at,
                                       reported_commission=d.get("commission"),reported_fees=d.get("fees")))
            continue
        price=Decimal(str(d["filled_price"]))
        if not price.is_finite() or price<=0 or not contract or side not in ("buy_to_open","sell_to_close") or not ordered or qty>ordered:
            raise ValueError("Fill does not match journal terms")
        fills.append(dict(order_id=key,client_id=client,contract=contract,side=side,quantity=int(qty),
                          price=str(price),premium=str(qty*price*100),filled_time=d.get("filled_time"),
                          reported_commission=d.get("commission"),reported_fees=d.get("fees"),
                          approval=approval,state=state))
    return dict(account_key=account_key,fills=fills,unresolved=unresolved,claim_count=len(rows),
                zero_fills=zero_fills,incomplete_lineage=incomplete,true_net_profit=None)

def closed_session(inventory, *, session, provenance, settlement, operating):
    """Calculate a single, independently reconciled day; missing evidence suppresses net.

    settlement is a trusted account reconciliation for this session, including
    complete per-client USD charges and independently confirmed opening/closing
    positions. The caller selects and reconciles the journal population first.
    """
    from datetime import datetime
    from importlib import import_module
    from midas_core.session_calendar import ET, validate_sessions
    ben=import_module("agents.12-ben.ben")
    if provenance not in {"synthetic","Webull PaperTrade"}:
        raise ValueError("Explicit paper provenance required")
    result=dict(session=session,provenance=provenance,true_net_profit=None,status="provisional")
    if provenance=="Webull PaperTrade" and inventory.get("incomplete_lineage")!=[]:
        return result
    if (not inventory.get("account_key") or settlement.get("account_key")!=inventory["account_key"] or settlement.get("session")!=session or settlement.get("coverage_verified") is not True
            or settlement.get("currency")!="USD" or settlement.get("open_positions")!={}
            or settlement.get("closing_positions")!={} or inventory["unresolved"]):
        return result
    if operating.get("actual_trading_days_in_month") is None:
        return result
    validate_sessions([session],operating["actual_trading_days_in_month"])
    if (operating.get("complete") is not True or not isinstance(operating.get("monthly_bills"),list)
            or not isinstance(operating.get("cost_records"),list)):
        return result
    if any(type(c.get("included_in_monthly_baseline", False)) is not bool for c in operating["cost_records"]):
        raise ValueError("Monthly cost inclusion must be explicit")
    charges=[c for c in operating["cost_records"] if not c.get("included_in_monthly_baseline")]
    ids=[c.get("id") for c in charges]
    if any(not i for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("Duplicate or missing incremental cost identity")
    for c in charges+operating["monthly_bills"]:
        if c.get("actual_amount") is not None:
            amount=Decimal(str(c["actual_amount"]))
            if not amount.is_finite() or amount<0:
                raise ValueError("Invalid operating cost")
    fills=inventory["fills"]
    zero_fills=inventory.get("zero_fills",[])
    fees=settlement.get("all_in_order_fees")
    orders=fills+zero_fills
    if (not isinstance(fees,dict) or set(fees)!={f["client_id"] for f in orders}
            or len(fees)!=len(orders) or any(value is None for value in fees.values())):
        return result
    positions={}
    premium=Decimal(0)
    costs=Decimal(0)
    events=[]
    for f in orders:
        fee=Decimal(str(fees[f["client_id"]]))
        reported=[Decimal(str(f[k])) for k in ("reported_commission","reported_fees") if f.get(k) is not None]
        if (not fee.is_finite() or fee<0 or any(not x.is_finite() or x<0 for x in reported)
                or sum(reported)>fee):
            return result
        costs+=fee
    for item in zero_fills:
        if not item.get("approved_at"):
            return result
        stamp=datetime.fromisoformat(item["approved_at"])
        if stamp.utcoffset() is None or stamp.astimezone(ET).date().isoformat()!=session:
            return result
    for f in fills:
        ts=f.get("filled_time")
        if not ts or not f.get("approval") or f["state"]!="terminal":
            return result
        dt=datetime.fromisoformat(ts)
        if dt.utcoffset() is None or dt.astimezone(ET).date().isoformat()!=session:
            return result
        q=Decimal(str(f["quantity"]))
        price=Decimal(str(f["price"]))
        if not all(x.is_finite() for x in (q,price)) or q<=0 or price<=0:
            raise ValueError("Invalid settlement amount")
        if f["side"] not in {"buy_to_open","sell_to_close"} or q!=q.to_integral_value():
            raise ValueError("Invalid option side or quantity")
        signed=q if f["side"]=="buy_to_open" else -q
        events.append((dt,f["contract"],signed))
        positions[f["contract"]]=positions.get(f["contract"],0)+signed
        premium-=signed*price*100
    running={}
    for dt,contract,signed in sorted(events):
        running[contract]=running.get(contract,0)+signed
        if running[contract]<0:
            return result
    if any(positions.values()):
        return result
    billed=ben.audit(dict(mode="paper",actual_trading_days_in_month=operating["actual_trading_days_in_month"],
                          trading_days_covered=1,monthly_bills=operating["monthly_bills"],
                          cost_records=operating["cost_records"]))["financial_summary"]
    cost_fields=("monthly_operating_cost","incremental_actual_cost","allocated_operating_cost",
                 "pending_cost_ids","pending_monthly_bills","monthly_billed_by_category","cost_basis")
    result.update(gross_realized_pnl=str(premium),actual_order_costs=str(costs),
                  operating_costs={k:billed[k] for k in cost_fields})
    if billed["target_status"]=="final":
        from decimal import ROUND_HALF_UP
        monthly=sum((Decimal(str(c["actual_amount"])) for c in operating["monthly_bills"]),Decimal(0))
        incremental=sum((Decimal(str(c["actual_amount"])) for c in charges),Decimal(0))
        net=premium-costs-monthly/operating["actual_trading_days_in_month"]-incremental
        result.update(true_net_profit=str(net.quantize(Decimal(".01"),rounding=ROUND_HALF_UP)),status="final")
    return result
