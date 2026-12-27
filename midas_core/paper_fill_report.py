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


def jimmy_account_review(inventory, *, session, provenance, settlement, operating,
                         expected_close, now):
    """Adapt existing reconciled flat option settlement, not broker execution.

    The trusted accounting caller must independently reconcile the complete
    account, all execution dates (not just the last cumulative fill time),
    opening/closing bank and nontrade balance movements. No new source,
    journal or assumed balances. Stock/carryover and exercise cases are
    deliberately unsupported by this existing option settlement path.
    Return None on incomplete evidence; no partial zero-profit assertion.
    """
    from datetime import datetime,date
    import re
    from decimal import InvalidOperation
    from midas_core.session_calendar import ET, session_hours
    from midas_core.pythagoras import utc

    def amount(v):
        if v is None or isinstance(v,bool):
            raise ValueError("Missing amount")
        d=Decimal(str(v))
        if not d.is_finite():
            raise ValueError("Invalid amount")
        return d

    def stamp(v):
        dt=datetime.fromisoformat(v)
        if dt.utcoffset() is None:
            raise ValueError("Missing timezone")
        return utc(dt)

    try:
        if provenance not in {"synthetic","Webull PaperTrade"}:
            return None
        day=date.fromisoformat(session)
        bounds=session_hours(day)
        if not bounds or now.utcoffset() is None or expected_close.utcoffset() is None:
            return None
        close,clock=utc(expected_close),utc(now)
        if (close<utc(bounds[1]) or close.astimezone(ET).date()!=day
                or clock.astimezone(ET).date()!=day or clock<close):
            return None
        observed=stamp(settlement["observed_at"])
        if (not close<=observed<=clock or settlement["provenance"]!=provenance
                or settlement["execution_coverage_verified"] is not True
                or settlement["exercise_or_assignment"] is not False
                or settlement["open_orders"]!=[]):
            return None
        fills=inventory["fills"]
        if not isinstance(fills,list):
            return None
        # A terminal cumulative order average is usable for this day only
        # when the independent broker reconciliation confirms every fill
        # on that order belongs to this session.
        ids=[f["client_id"] for f in fills]
        confirmed=settlement["same_session_execution_ids"]
        if (not isinstance(confirmed,list) or len(ids)!=len(set(ids))
                or len(confirmed)!=len(set(confirmed)) or set(ids)!=set(confirmed)):
            return None
        for f in fills:
            symbol=f["contract"]
            m=re.fullmatch(r"SPY *(\d{6})[CP](\d{8})",symbol)
            if (not m or m[1]!=day.strftime("%y%m%d") or int(m[2])<=0
                    or stamp(f["filled_time"])>observed):
                return None
        result=closed_session(inventory,session=session,provenance=provenance,
                              settlement=settlement,operating=operating)
        if result["status"]!="final":
            return None
        bank=settlement["bank"]
        if (bank["verified"] is not True or bank["nontrade_movements_verified"] is not True
                or bank["account_key"]!=inventory["account_key"] or bank["currency"]!="USD"
                or bank["session"]!=session or bank["provenance"]!=provenance):
            return None
        start_at,end_at=stamp(bank["opening_observed_at"]),stamp(bank["closing_observed_at"])
        if (start_at.astimezone(ET).date()!=day or start_at>utc(bounds[0])
                or not close<=end_at<=observed or any(not start_at<=stamp(f["filled_time"])<=end_at
                                                     for f in fills)):
            return None
        opening,closing,adjustments=map(amount,(bank["opening_bank"],bank["closing_bank"],
                                                bank["net_nontrade_movements"]))
        # Broker balance is independently observed, not reconstructed from
        # true net (which also includes external operating expenses).
        if opening<0 or closing<0 or closing-opening!=(
                amount(result["gross_realized_pnl"])-amount(result["actual_order_costs"])+adjustments):
            return None
        fees=settlement["all_in_order_fees"]
        by_symbol={}
        for f in fills:
            symbol=f["contract"]
            row=by_symbol.setdefault(symbol,dict(symbol=symbol,instrument_type="option",
                bought_quantity=0,sold_quantity=0,bought_usd=Decimal(0),sold_usd=Decimal(0),
                buy_fees=Decimal(0),sell_fees=Decimal(0)))
            q=int(f["quantity"])
            side="bought" if f["side"]=="buy_to_open" else "sold"
            row[side+"_quantity"]+=q
            row[side+"_usd"]+=amount(f["price"])*q*100
            row["buy_fees" if side=="bought" else "sell_fees"]+=amount(fees[f["client_id"]])
        trades=[]
        for symbol,row in sorted(by_symbol.items()):
            if row["bought_quantity"]!=row["sold_quantity"]:
                return None
            basis=row["bought_usd"]+row.pop("buy_fees")
            net=row["sold_usd"]-basis-row.pop("sell_fees")
            if basis<=0:
                return None
            row.update(realized_net=str(net),realized_cost_basis=str(basis))
            for key in ("bought_usd","sold_usd"):
                row[key]=str(row[key])
            trades.append(row)
        if sum((amount(r["realized_net"]) for r in trades),Decimal(0))!=(
                amount(result["gross_realized_pnl"])-amount(result["actual_order_costs"])):
            return None
        return dict(account_key=inventory["account_key"],session=session,mode="paper",
                    currency="USD",provenance=("synthetic" if provenance=="synthetic" else "forward_observation"),
                    coverage_verified=True,costs_verified=True,as_of=observed.isoformat(),
                    opening_bank=str(opening),closing_bank=str(closing),
                    daily_true_net=result["true_net_profit"],trades=trades,positions=[])
    except (AttributeError,KeyError,TypeError,ValueError,InvalidOperation,OverflowError):
        return None
