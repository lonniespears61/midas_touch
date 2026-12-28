"""Account-wide coverage of the existing Joe reviews, not a new strategy.

An independently verified stock-capable account reader is required. Never
infer inventory from the active pattern manifest or completed trades.
No broker calls or order authority.
"""
import json
import re

from midas_core.approved_paper_execution import fresh,snapshot_id
from midas_core.trade_opportunity import EquityInstrument,_id
from midas_core.prospective_outcome_ledger import _iso
from midas_core.pythagoras import utc

VERSION="whole-holding-review.v1"
MAX_HOLDINGS=1000
_OCC=re.compile(r"[A-Z][A-Z0-9.]{0,5}\d{6}[CP]\d{8}",re.ASCII)


def verified_inventory(snapshot,*,account,sid,now):
    now=utc(now)
    if (not isinstance(snapshot,dict) or snapshot["account"]!=account
            or snapshot["ownership_verified"] is not True or snapshot_id(snapshot)!=sid
            or type(snapshot["open_order_count"]) is not int or snapshot["open_order_count"]!=0
            or not isinstance(snapshot["positions"],list) or len(snapshot["positions"])>MAX_HOLDINGS):
        raise ValueError("Complete reconciled account required")
    stamp=fresh(snapshot["observed_at"],now)
    rows=[]
    seen=set()
    for p in snapshot["positions"]:
        if (p["account"]!=account or not isinstance(p["contract_id"],str)
                or not p["contract_id"].strip() or type(p["quantity"]) is not int
                or type(p["available_quantity"]) is not int
                or not 0<=p["available_quantity"]<=p["quantity"] or p["quantity"]<=0):
            raise ValueError("Invalid reconciled holding")
        symbol=p["contract_id"].replace(" ","")
        if symbol in seen:
            raise ValueError("Duplicate holding identity")
        seen.add(symbol)
        identity=p.get("instrument_identity")
        kind="unknown"
        if isinstance(identity,str) and identity.startswith("equity:"):
            try:
                category,ticker,security_id=json.loads(identity[len("equity:"):])
                equity=EquityInstrument(ticker,category,security_id)
                if equity.instrument==identity and ticker==symbol:
                    kind="stock"
            except (ValueError,TypeError):
                pass
        elif _OCC.fullmatch(symbol):
            kind="option"
        rows.append(dict(symbol=symbol,instrument=identity if isinstance(identity,str) else None,
                         instrument_type=kind,quantity=p["quantity"],
                         available_quantity=p["available_quantity"]))
    return dict(version=VERSION,snapshot_id=sid,observed_at=_iso(stamp),
                holdings=sorted(rows,key=lambda r:r["symbol"]),order_authorized=False)


def review_inventory(inventory,reviews,*,now):
    """Report every owned position, including those lacking a quote or plan.

    A review is current only at the exact same reconciled snapshot and actual
    holding quantity. Unknown prior history or absent forecast is not HOLD.
    Existing Joe decisions remain the sole action recommendations.
    """
    now=utc(now)
    result=dict(version=VERSION,as_of=_iso(now),status="inventory_unverified",
                snapshot_id=None,holdings=[],all_reviewed=False,order_authorized=False)
    if inventory is None:
        return result
    try:
        if inventory["version"]!=VERSION or inventory["order_authorized"] is not False:
            return result
        fresh(inventory["observed_at"],now)
        sid=inventory["snapshot_id"]
        holdings=inventory["holdings"]
        if not isinstance(sid,str) or not sid or not isinstance(holdings,list) or len(holdings)>MAX_HOLDINGS:
            return result
    except (KeyError,TypeError,ValueError):
        return result
    result["snapshot_id"]=sid
    for row in holdings:
        matches={}
        if row["instrument_type"]!="unknown":
            for route in reviews:
                d=route.get("decision")
                if (not isinstance(d,dict) or d.get("position_review_id")!=sid
                        or not isinstance(d.get("symbol"),str)
                        or d["symbol"].replace(" ","")!=row["symbol"]
                        or (row["instrument"] is not None and d.get("instrument")!=row["instrument"])
                        or d.get("order_authorized") is not False
                        or not d.get("decision_id")):
                    continue
                try:
                    fresh(d["as_of"],now)
                except (KeyError,TypeError,ValueError):
                    continue
                matches[d["decision_id"]]=dict(d,review_required=bool(d.get("review_required") or route.get("review_required")))
        item=dict(row,status="no_current_review",decision=None)
        if row["instrument_type"]=="unknown":
            item["status"]="identity_unverified"
        elif len(matches)>1:
            item["status"]="ambiguous_review"
        elif matches:
            d=next(iter(matches.values()))
            item["decision"]=d
            if (d["action"] in ("HOLD","SELL") and d["quantity"]==row["quantity"]
                    and not d["review_required"]):
                item["status"]="reviewed"
            else:
                item["status"]="review_required"
        result["holdings"].append(item)
    result["all_reviewed"]=all(r["status"]=="reviewed" for r in result["holdings"])
    result["status"]="reviewed" if result["all_reviewed"] else "holding_review_incomplete"
    result["review_id"]=_id(result)
    return result
