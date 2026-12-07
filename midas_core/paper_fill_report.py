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
    return dict(fills=fills,unresolved=unresolved,claim_count=len(rows),true_net_profit=None)
