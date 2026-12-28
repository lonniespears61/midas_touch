"""Read existing reconciled paper fills, without broker calls or journal writes.

Supports exact option contracts and independently scoped stock listings with
fully filled single-entry/single-exit cycles. Unsupported partial or scaled positions remain unknown
rather than inventing a completed cycle. Actual net costs are supplied only
by independently verified reconciliation, not guessed from provider fields.
"""
from contextlib import closing
from datetime import datetime
from decimal import Decimal,InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from midas_core.approved_paper_execution import fresh,snapshot_id
from midas_core.pythagoras import utc
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import VerifiedQuote,FRESH,_id

VERSION="confirmed-trade-state.v1"
MAX_ORDERS=10000


def _time(v):
    return utc(datetime.fromisoformat(v))


def _amount(v):
    d=Decimal(str(v))
    if not d.is_finite():
        raise ValueError("Nonfinite fill amount")
    return d


def _sign(d):
    return "profit" if d>0 else "loss" if d<0 else "flat"


class ConfirmedTradeStateReader:
    """Trusted local adapter for the existing account snapshot and journal.

    Call outside any order transaction. Read-only consistent SQLite snapshot.
    The account snapshot must cover the exact reconciled account; the journal
    must be the authorized complete Midas paper-order journal for that account.
    No inference of a trade from a quote, a submitted order, or an ACK.
    """
    def __init__(self,journal,account):
        self.path=Path(journal).resolve(strict=True)
        if not isinstance(account,str) or not account.strip():
            raise ValueError("Exact verified paper account required")
        self.account=account
        self.account_key=sha256(account.encode()).hexdigest()

    def __call__(self,reference,snapshot,now,*,closed_costs=None,stock_history=None):
        now=utc(now)
        if (not isinstance(reference,VerifiedQuote) or reference.instrument_type not in ("option","stock")
                or snapshot["account"]!=self.account or snapshot["ownership_verified"] is not True
                or type(snapshot["open_order_count"]) is not int or snapshot["open_order_count"]!=0):
            raise ValueError("Unsupported or unreconciled account state")
        observed=fresh(snapshot["observed_at"],now)
        if not reference.available_at<=now<=reference.event_at+FRESH:
            raise ValueError("Stale or future quote")
        stock=reference.instrument_type=="stock"
        if stock:
            # The existing journal is not yet a stock execution provider.
            # Require independent proof that it covers this exact listing
            # from a known flat starting state, including external trades.
            if (not isinstance(stock_history,dict)
                    or stock_history.get("account")!=self.account
                    or stock_history.get("snapshot_id")!=snapshot_id(snapshot)
                    or stock_history.get("instrument")!=reference.contract.instrument
                    or stock_history.get("verified") is not True
                    or stock_history.get("complete_from_flat") is not True
                    or not isinstance(stock_history.get("evidence_id"),str)
                    or not stock_history["evidence_id"].strip()
                    or fresh(stock_history["observed_at"],now)>observed):
                raise ValueError("Stock transaction history scope unverified")
        symbol=reference.contract.provider_id.replace(" ","")
        held_rows=[p for p in snapshot["positions"] if p["contract_id"].replace(" ","")==symbol]
        if len(held_rows)>1 or any(p["account"]!=self.account for p in held_rows):
            raise ValueError("Ambiguous held contract")
        if stock and any(p.get("instrument_identity")!=reference.contract.instrument for p in held_rows):
            raise ValueError("Stock listing identity unverified")
        held=held_rows[0]["quantity"] if held_rows else 0
        if type(held) is not int or held<0:
            raise ValueError("Invalid held quantity")
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            pending=db.execute("""SELECT 1 FROM paper_submission_state
                     WHERE account_key=? AND state NOT IN ('terminal','confirmed_not_placed')
                     LIMIT 1""",(self.account_key,)).fetchone()
            if pending:
                raise ValueError("Unresolved paper claim")
            rows=db.execute("""SELECT s.order_id,s.client_id,t.contract,t.side,t.quantity,
                       e.detail,e.observed_at,a.approved_at,a.metadata,s.fingerprint
                   FROM webull_paper_submissions s
                   JOIN paper_terminal_evidence e USING(account_key,order_id)
                   LEFT JOIN paper_order_terms t USING(account_key,order_id)
                   LEFT JOIN paper_approval_evidence a USING(account_key,order_id)
                   WHERE s.account_key=? AND (t.contract IS NULL OR replace(t.contract,' ','')=?)
                   ORDER BY e.observed_at,s.order_id LIMIT ?""",
                   (self.account_key,symbol,MAX_ORDERS+1)).fetchall()
        if len(rows)>MAX_ORDERS:
            raise ValueError("Bounded historical trade evidence exceeded")
        fills=[]
        consumed=set()
        for oid,cid,contract,side,quantity,raw,seen,approved,metadata,fingerprint in rows:
            detail=json.loads(raw)
            recorded=_time(seen)
            if recorded>observed:
                raise ValueError("Snapshot predates reconciled terminal state")
            amount=_amount(detail["filled_quantity"])
            if amount==0:
                if detail["status"]=="FILLED":
                    raise ValueError("Contradictory terminal fill")
                continue
            sides=("buy","sell") if stock else ("buy_to_open","sell_to_close")
            if (contract is None or side not in sides
                    or type(quantity) is not int or quantity<=0 or amount!=quantity
                    or detail["status"]!="FILLED" or detail.get("client_order_id")!=cid):
                raise ValueError("Partial or unsupported fill needs reconciliation")
            price=_amount(detail["filled_price"])
            when=_time(detail["filled_time"])
            approval=json.loads(metadata)
            if stock and approval.get("instrument_identity")!=reference.contract.instrument:
                raise ValueError("Stock fill listing identity unverified")
            if (price<=0 or not _time(approved)<=when<=recorded<=observed
                    or approval["fingerprint"]!=fingerprint
                    or not isinstance(approval["joe_decision_id"],str)
                    or not approval["joe_decision_id"]):
                raise ValueError("Fill lineage or clock unverified")
            predictions=approval.get("prediction_ids")
            if not isinstance(predictions,list) or any(not isinstance(x,str) or not x for x in predictions):
                raise ValueError("Prediction lineage unverified")
            consumed.update(predictions)
            fills.append(dict(order_id=oid,decision_id=approval["joe_decision_id"],
                        prediction_ids=predictions,action="BUY" if side==sides[0] else "SELL",
                        quantity=quantity,price=str(price),filled_at=_iso(when),
                        confirmed_at=_iso(recorded),evidence_id=_id([self.account_key,oid,detail,seen,approval])))
        fills.sort(key=lambda f:f["filled_at"])
        entry=None
        prior=None
        for fill in fills:
            if prior and fill["filled_at"]<=prior["filled_at"]:
                raise ValueError("Ambiguous fill chronology")
            if fill["action"]=="BUY":
                if entry is not None:
                    raise ValueError("Scaled holdings need lot reconciliation")
                entry=fill
            else:
                if entry is None or entry["quantity"]!=fill["quantity"]:
                    raise ValueError("Unmatched or partial exit")
                entry=None
            prior=fill
        if (entry["quantity"] if entry else 0)!=held:
            raise ValueError("Journal fills and verified holdings disagree")
        if prior and _time(prior["confirmed_at"])>now:
            raise ValueError("Trade confirmation is not yet known")
        # A still-fresh quote may predate a newly confirmed fill. Use its
        # original timestamp and the actual current decision clock; never
        # relabel it as a new market observation.
        profile=dict(version=VERSION,phase="held_after_buy" if entry else
                     "flat_after_sell" if prior else "flat_no_history",
                     prior_realized="unknown" if (not entry and prior) or (entry and len(fills)>=3) else "not_applicable")
        net=None
        closed=fills[-2] if entry and len(fills)>=3 else prior if not entry else None
        if closed and closed["action"]=="SELL":
            buy=fills[-3] if entry else fills[-2]
            gross=(Decimal(closed["price"])-Decimal(buy["price"]))*closed["quantity"]*reference.contract.multiplier
            profile["prior_gross"]=_sign(gross)
            # Explicit separately reconciled actual cost evidence, exact
            # round-trip IDs and snapshot. Broker fee-field semantics are
            # not assumed; missing costs do not become zero.
            if closed_costs is not None:
                if (closed_costs["snapshot_id"]!=snapshot_id(snapshot)
                        or closed_costs["verified"] is not True
                        or closed_costs["buy_order_id"]!=buy["order_id"]
                        or closed_costs["sell_order_id"]!=closed["order_id"]
                        or not _time(closed["confirmed_at"])<=fresh(closed_costs["observed_at"],now)<=observed
                        or not closed_costs["evidence_id"]):
                    raise ValueError("Closed cost evidence mismatch")
                cost=_amount(closed_costs["actual_total_cost"])
                if cost<0:
                    raise ValueError("Invalid actual cost")
                net=gross-cost
                profile["prior_realized"]=_sign(net)
        if entry:
            profile["entry_price_relation"]=_sign(reference.bid-Decimal(entry["price"]))
        return dict(version=VERSION,profile=profile,reference_id=reference.evidence_id,
                    instrument=reference.contract.instrument,snapshot_id=snapshot_id(snapshot),
                    observed_at=_iso(now),quantity=held,last_fill=prior,
                    consumed_prediction_ids=sorted(consumed),
                    prior_realized_net=None if net is None else str(net),
                    elapsed_since_fill_seconds=(now-_time(prior["filled_at"])).total_seconds() if prior else None,
                    evidence_id=_id([self.account_key,snapshot_id(snapshot),fills,closed_costs,stock_history]) if stock else
                                _id([self.account_key,snapshot_id(snapshot),fills,closed_costs]),
                    actual_fill_evidence=True,order_authorized=False)


def state_profile(state,reference,now,stage):
    """Only stable state labels pool; raw IDs/prices/times remain evidence."""
    if state is None:
        return None
    if (not isinstance(state,dict) or state["version"]!=VERSION
            or state["actual_fill_evidence"] is not True or state["order_authorized"] is not False
            or state["instrument"]!=reference.contract.instrument
            or state["reference_id"]!=reference.evidence_id
            or not reference.available_at<=_time(state["observed_at"])<=now
            or type(state["quantity"]) is not int or state["quantity"]<0
            or not isinstance(state["profile"],dict)
            or state["profile"]["version"]!=VERSION):
        raise ValueError("Unverified current trade state")
    phase=state["profile"]["phase"]
    if stage=="entry" and state["quantity"]==0 and phase in ("flat_after_sell","flat_no_history"):
        return state["profile"]
    if stage=="hold" and state["quantity"]>0 and phase=="held_after_buy":
        return state["profile"]
    return None
