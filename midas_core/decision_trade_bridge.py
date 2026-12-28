"""Trusted read-only handoff from persisted Joe recommendations to paper runtime.

No order submission, authorization, strategy selection or scheduler here.
Only final batch selections and direct non-candidate decisions are eligible.
The existing PaperDecisionRuntime independently checks authorization and risk.
"""
import json
from datetime import datetime,timedelta
from decimal import Decimal
from midas_core.approved_paper_execution import fresh,snapshot_id
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso
from midas_core.trade_opportunity import _id,FRESH
from midas_core.pythagoras import utc


class DecisionTradeReader:
    def __init__(self,ledger,*,account,read_snapshot):
        if (not isinstance(ledger,ProspectiveLedger) or ledger.provenance!="forward_observation"
                or not isinstance(account,str) or not account.strip() or not callable(read_snapshot)):
            raise ValueError("Trusted forward ledger and paper account required")
        self.ledger,self.account,self.read_snapshot=ledger,account,read_snapshot

    def __call__(self,decision_id):
        if not isinstance(decision_id,str) or not decision_id:
            raise ValueError("Exact decision ID required")
        now=utc(self.ledger.clock())
        db=self.ledger.db
        # Query only explicit finalized decisions. Never use candidate-only
        # routes or a batch's unselected entry, even if it recommends BUY.
        matches=[]
        for table,column in (("pattern_cycle_dispositions","received"),
                             ("pattern_cycle_reevaluations","evaluated_at"),
                             ("pattern_entry_batches","evaluated_at")):
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                continue
            rows=db.execute(f"SELECT payload FROM {table} WHERE {column} BETWEEN ? AND ?",
                            (_iso(now-timedelta(seconds=5)),_iso(now))).fetchall()
            for (encoded,) in rows:
                record=json.loads(encoded)
                if table=="pattern_entry_batches":
                    selected=record.get("selected")
                    if selected and selected.get("decision_id")==decision_id:
                        if record.get("status")!="next_entry_selected":
                            raise ValueError("Batch selection not finalized")
                        matches.extend(r["evaluation"] for r in record["candidates"]
                                       if r["evaluation"].get("decision")==selected)
                    # Exits remain independent position reviews, not entry selections.
                    for row in record["candidates"]:
                        route=row["evaluation"]
                        d=route.get("decision") or {}
                        if d.get("decision_id")==decision_id and d.get("action")=="SELL":
                            matches.append(route)
                else:
                    route=record.get("decision")
                    if isinstance(route,dict) and (route.get("decision") or {}).get("decision_id")==decision_id:
                        if route.get("candidate_only") is not True:
                            matches.append(route)
        if not matches or any(r!=matches[0] for r in matches):
            raise ValueError("Missing or conflicting finalized decision")
        route=matches[0]
        d=route["decision"]
        if (d["decision_id"]!=_id({k:v for k,v in d.items() if k!="decision_id"})
                or d["provenance"]!="forward_observation" or d["paper_only"] is not True
                or d["order_authorized"] is not False or d["actual_fills"] is not False
                or route["order_authorized"] is not False or route["actual_fills"] is not False
                or route["review_required"] is not False or d["review_required"] is not False):
            raise ValueError("Unverified observation-only decision")
        fresh(d["as_of"],now)
        if d["action"] not in ("BUY","SELL"):
            raise ValueError("No executable action")
        stock=d["trade_type"] in ("fmp","buy_hold") and d["quantity_unit"]=="shares"
        if not stock and (d["trade_type"]!="spy_0dte" or d["quantity_unit"]!="contracts"):
            raise ValueError("Unsupported instrument or quantity unit")
        audit=route.get("context_evidence",{})
        sid=d["position_review_id"]
        snapshot=self.read_snapshot(sid)
        if (audit.get("status")!="account_verified" or audit.get("snapshot_id")!=sid
                or not audit.get("mode_evidence_id") or snapshot_id(snapshot)!=sid
                or snapshot["account"]!=self.account or snapshot["ownership_verified"] is not True
                or type(snapshot["open_order_count"]) is not int or snapshot["open_order_count"]!=0):
            raise ValueError("Independent paper account evidence required")
        fresh(snapshot["observed_at"],now)
        quantity=d["quantity"]
        if type(quantity) is not int or quantity<=0:
            raise ValueError("Invalid exact quantity")
        buying=d["action"]=="BUY"
        price=Decimal(d["entry_limit"] if buying else d["exit_reference_bid"])
        if not price.is_finite() or price<=0:
            raise ValueError("Invalid decision limit")
        if buying:
            if (audit.get("budget_status")!="candidate_funded_and_risk_screened"
                    or audit.get("risk_screen_approved") is not True
                    or not audit.get("funds_evidence_id")
                    or audit.get("proposed_quantity")!=quantity
                    or Decimal(audit["available_funds"])<Decimal(d["estimated_purchase_plus_costs"])):
                raise ValueError("Entry funding/risk evidence missing")
            fresh(d["as_of"],now)
            if now>=datetime.fromisoformat(d["exit_cutoff"]):
                raise ValueError("Entry cutoff reached")
        elif audit.get("available_quantity",0)<quantity:
            raise ValueError("Verified closing quantity missing")
        fid=d.get("forecast_id")
        if buying and not fid:
            raise ValueError("Entry requires original prediction")
        if fid:
            row=db.execute("SELECT payload FROM pattern_forecasts WHERE id=?",(fid,)).fetchone()
            if row is None:
                raise ValueError("Original prediction missing")
            forecast=json.loads(row[0])
            if (forecast["forecast_id"]!=fid or forecast["reference"]["evidence_id"]!=route["reference_id"]
                    or forecast["profile"]["instrument"]!=d["instrument"]
                    or forecast["profile"]["costs"]["quantity"]!=quantity
                    or forecast["reference"]["provenance"]!="forward_observation"
                    or forecast["order_authorized"] is not False or forecast["actual_fills"] is not False
                    or not utc(datetime.fromisoformat(forecast["reference"]["available_at"]))<=now
                    <=utc(datetime.fromisoformat(forecast["reference"]["event_at"]))+FRESH):
                raise ValueError("Prediction lineage mismatch")
        if route["reference_id"] not in d["evidence_ids"]:
            raise ValueError("Original observation missing")
        extra={}
        if stock:
            # Listing mapping and session bounds must come from independently
            # verified context; never infer a provider ID from a ticker.
            proof=audit.get("stock_execution")
            if (not isinstance(proof,dict) or proof.get("verified") is not True
                    or proof.get("instrument")!=d["instrument"]
                    or proof.get("snapshot_id")!=sid or proof.get("reference_id")!=route["reference_id"]
                    or not isinstance(proof.get("provider_instrument_id"),str)
                    or not proof["provider_instrument_id"].strip()
                    or proof.get("session_kind") not in ("regular","premarket","afterhours")
                    or not datetime.fromisoformat(proof["session_start"])<=now<datetime.fromisoformat(proof["session_end"])):
                raise ValueError("Independent stock execution scope missing")
            fresh(proof["observed_at"],now)
            extra=dict(instrument_type="stock",instrument_identity=d["instrument"],
                       provider_instrument_id=proof["provider_instrument_id"],
                       session_kind=proof["session_kind"],session_start=proof["session_start"],
                       session_end=proof["session_end"])
        return dict(id=decision_id,timestamp=d["as_of"],snapshot_id=sid,
                    paper_account_id=self.account,origin="forward_paper",paper_only=True,
                    contract_id=d["symbol"],quantity=quantity,action="enter" if buying else "exit",
                    limit_price=str(price),reason=d["reason"],rules_version=d["version"],
                    prediction_ids=[fid] if fid else [],jones_ids=[route["reference_id"]],**extra)
