"""Read cumulative broker fills once per claim; never infer an actual fee or a fill."""
import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path


def fill_inventory(journal, account_key):
    """Read one consistent journal snapshot. Output is not a net performance report."""
    path = Path(journal).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(path, uri=True)) as db:
        db.execute("BEGIN")
        rows = db.execute("""SELECT s.order_id,s.client_id,s.state,x.contract,x.side,x.quantity,
                COALESCE(t.detail,o.detail),a.metadata
            FROM paper_submission_state s LEFT JOIN paper_order_terms x USING(account_key,order_id)
            LEFT JOIN paper_terminal_evidence t USING(account_key,order_id)
            LEFT JOIN paper_observed_detail o USING(account_key,order_id)
            LEFT JOIN paper_approval_evidence a USING(account_key,order_id)
            WHERE s.account_key=? ORDER BY s.order_id""",(account_key,)).fetchall()
    fills, unresolved = [], []
    for key,client,state,contract,side,ordered,raw,metadata in rows:
        if state=="confirmed_not_placed":
            continue
        if state!="terminal":
            unresolved.append(key)
        if not raw:
            continue
        d=json.loads(raw)
        qty=Decimal(str(d["filled_quantity"]))
        if not qty.is_finite() or qty<0 or qty!=qty.to_integral_value() or d["client_order_id"]!=client:
            raise ValueError("Invalid cumulative fill identity or quantity")
        if not qty:
            continue
        price=Decimal(str(d["filled_price"]))
        if not price.is_finite() or price<=0 or not contract or side not in ("buy_to_open","sell_to_close") or not ordered or qty>ordered:
            raise ValueError("Fill does not match journal terms")
        fills.append(dict(order_id=key,client_id=client,contract=contract,side=side,quantity=int(qty),
                          price=str(price),premium=str(qty*price*100),filled_time=d.get("filled_time"),
                          reported_commission=d.get("commission"),reported_fees=d.get("fees"),
                          approval=json.loads(metadata) if metadata else None,state=state))
    return dict(account_key=account_key,fills=fills,unresolved=unresolved,claim_count=len(rows),true_net_profit=None)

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
    if (not inventory.get("account_key") or settlement.get("account_key")!=inventory["account_key"] or settlement.get("session")!=session or settlement.get("coverage_verified") is not True
            or settlement.get("currency")!="USD" or settlement.get("open_positions")!={}
            or settlement.get("closing_positions")!={} or inventory["unresolved"]):
        return result
    validate_sessions([session],operating["actual_trading_days_in_month"])
    if operating.get("complete") is not True:
        return result
    fills=inventory["fills"]
    fees=settlement.get("all_in_order_fees",{})
    if set(fees)!={f["client_id"] for f in fills} or len(fees)!=len(fills):
        return result
    positions={}
    premium=Decimal(0)
    costs=Decimal(0)
    events=[]
    for f in fills:
        ts=f.get("filled_time")
        if not ts or not f.get("approval") or f["state"]!="terminal":
            return result
        dt=datetime.fromisoformat(ts)
        if dt.utcoffset() is None or dt.astimezone(ET).date().isoformat()!=session:
            return result
        q=Decimal(str(f["quantity"]))
        price=Decimal(str(f["price"]))
        fee=Decimal(str(fees[f["client_id"]]))
        if not all(x.is_finite() for x in (q,price,fee)) or fee<0 or q<=0 or price<=0:
            raise ValueError("Invalid settlement amount")
        if f["side"] not in {"buy_to_open","sell_to_close"} or q!=q.to_integral_value():
            raise ValueError("Invalid option side or quantity")
        signed=q if f["side"]=="buy_to_open" else -q
        events.append((dt,f["contract"],signed))
        positions[f["contract"]]=positions.get(f["contract"],0)+signed
        premium-=signed*price*100
        costs+=fee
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
    result.update(gross_realized_pnl=str(premium),actual_order_costs=str(costs),operating_costs=billed)
    if billed["target_status"]=="final":
        from decimal import ROUND_HALF_UP
        net=premium-costs-Decimal(str(billed["monthly_operating_cost"]))/operating["actual_trading_days_in_month"]-Decimal(str(billed["incremental_actual_cost"]))
        result.update(true_net_profit=str(net.quantize(Decimal(".01"),rounding=ROUND_HALF_UP)),status="final")
    return result
