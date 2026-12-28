"""Verified, observation-only account context for the existing Pi/Ben/Joe cycle.

The producer supplies independently verified, current local evidence, using
the existing account reader OUTSIDE the learning transaction. This adapter
only reads an immutable snapshot by ID. It never requests a fresh broker
snapshot, places an order, changes a risk limit or selects a trading rule
from forecast outcomes. Account equity is NOT spendable cash.
"""
import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation

from agents.agent_03_warren.risk import Warren
from midas_core.approved_paper_execution import fresh,snapshot_id
from midas_core.execution_mode import ExecutionMode,require_paper_mode
from midas_core.initial_decisions import TYPES
from midas_core.trade_opportunity import VerifiedQuote,CostEstimate
from midas_core.pythagoras import utc
from midas_core.confirmed_trade_state import state_profile
from midas_core.holding_review import verified_inventory

VERSION="verified-decision-context.v1"


def _label(value):
    return isinstance(value,str) and bool(value.strip())


def _money(value,*,signed=False):
    if isinstance(value,bool):
        raise ValueError("Invalid money")
    v=Decimal(str(value))
    if not v.is_finite() or (not signed and v<0):
        raise ValueError("Invalid money")
    return v


def _bound(proof,account,sid,now):
    """Independently verified evidence envelope, bound to the snapshot."""
    return (isinstance(proof,dict) and proof.get("account")==account
            and proof.get("snapshot_id")==sid and proof.get("verified") is True
            and _label(proof.get("evidence_id"))
            and fresh(proof["observed_at"],now) is not None)


class VerifiedDecisionContext:
    """Callable accepted by PatternLearningService.tick(decision_context=...).

    read_evidence(reference,now) supplies a local trusted envelope with
    trade_type, snapshot_id, account_mode, rule, and optional funds,
    hold_state, admission, overnight. read_snapshot is the existing account
    snapshot reader or a compatible independently verified reader; called
    only with an explicit immutable snapshot ID, never None. The local
    evidence producer, not this class, verifies stock listing mapping,
    account mode, historical rule selection and holding authorization.

    Warren assesses the actual candidate quantity, including conservative
    costs; no invented size scaling, cash from equity, or duplicate formula.
    A zero entry budget means this specific candidate failed, not a claim
    that all other sizes or instruments are forbidden.
    """
    def __init__(self,*,account,read_snapshot,read_evidence,warren,read_trade_state=None,read_inventory_evidence=None):
        if (not _label(account) or not callable(read_snapshot)
                or not callable(read_evidence) or not isinstance(warren,Warren)
                or (read_trade_state is not None and not callable(read_trade_state))
                or (read_inventory_evidence is not None and not callable(read_inventory_evidence))):
            raise ValueError("Explicit trusted paper readers and configured Warren required")
        self.account=account
        self.read_snapshot=read_snapshot
        self.read_evidence=read_evidence
        self.warren=warren
        self.read_trade_state=read_trade_state
        self.read_inventory_evidence=read_inventory_evidence

    def inventory(self,now):
        """Read the same independently verified account without broker calls."""
        now=utc(now)
        if self.read_inventory_evidence is None:
            return None
        try:
            evidence=self.read_inventory_evidence(now)
            sid=evidence["snapshot_id"]
            mode=evidence["account_mode"]
            if not _label(sid) or not _bound(mode,self.account,sid,now):
                return None
            require_paper_mode(ExecutionMode.PAPER,mode["mode"])
            snapshot=self.read_snapshot(sid)
            return verified_inventory(snapshot,account=self.account,sid=sid,now=now)
        except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation,
                RuntimeError,OSError,sqlite3.Error):
            return None

    def __call__(self,reference,now,requested_costs=None):
        if (not isinstance(reference,VerifiedQuote) or
                (requested_costs is not None and not isinstance(requested_costs,CostEstimate))):
            raise ValueError("Verified quote and explicit cost alternative required")
        now=utc(now)
        audit=dict(version=VERSION,status="account_context_unavailable",
                   budget_status="unknown",actual_fills=False,order_authorized=False)
        kind="spy_0dte" if reference.instrument_type=="option" else "buy_hold"
        ctx=dict(trade_type=kind,position=None,rule=None,context_evidence=audit)
        if self.read_trade_state is not None:
            ctx["trade_state"]=None
        try:
            evidence=(self.read_evidence(reference,now) if requested_costs is None
                      else self.read_evidence(reference,now,requested_costs))
            if not isinstance(evidence,dict):
                return ctx
            kind=evidence["trade_type"]
            if kind not in TYPES or reference.instrument_type!=(
                    "option" if kind=="spy_0dte" else "stock"):
                return ctx
            ctx["trade_type"]=kind
            sid=evidence["snapshot_id"]
            if not _label(sid):
                return ctx
            audit["snapshot_id"]=sid
            mode=evidence["account_mode"]
            if not _bound(mode,self.account,sid,now):
                audit["status"]="paper_mode_unverified"
                return ctx
            require_paper_mode(ExecutionMode.PAPER,mode["mode"])
            snapshot=self.read_snapshot(sid)
            if (not isinstance(snapshot,dict) or snapshot["account"]!=self.account
                    or snapshot["ownership_verified"] is not True
                    or snapshot_id(snapshot)!=sid
                    or type(snapshot["open_order_count"]) is not int
                    or snapshot["open_order_count"]!=0):
                audit["status"]="unreconciled_account_or_open_orders"
                return ctx
            stamp=fresh(snapshot["observed_at"],now)
            equity=_money(snapshot["equity"])
            committed=_money(snapshot["committed"])
            pnl=_money(snapshot["daily_realized_pnl"],signed=True)
            fees=_money(snapshot["fees"])
            if equity<=0 or not isinstance(snapshot["positions"],list):
                return ctx
            # The snapshot must cover the complete account. A stock symbol
            # alone is NOT listing identity. Existing option-only readers
            # reject unsupported stock holdings upstream; never infer flat.
            positions={}
            for p in snapshot["positions"]:
                if (not isinstance(p,dict) or p["account"]!=self.account
                        or not _label(p["contract_id"])
                        or type(p["quantity"]) is not int or type(p["available_quantity"]) is not int
                        or not 0<=p["available_quantity"]<=p["quantity"] or p["quantity"]<=0):
                    raise ValueError("Invalid reconciled holding")
                symbol=p["contract_id"].replace(" ","")
                if symbol in positions:
                    raise ValueError("Duplicate reconciled holding")
                positions[symbol]=p
            symbol=reference.contract.provider_id.replace(" ","")
            row=positions.get(symbol)
            if row is not None and reference.instrument_type=="stock" and (
                    row.get("instrument_identity")!=reference.contract.instrument):
                audit["status"]="stock_listing_identity_unverified"
                return ctx
            if row is not None and row.get("instrument_identity",reference.contract.instrument)!=reference.contract.instrument:
                audit["status"]="holding_identity_mismatch"
                return ctx
            held=row["quantity"] if row else 0
            available=row["available_quantity"] if row else 0
            pos=dict(paper_only=True,provenance=reference.provenance,
                     instrument=reference.contract.instrument,review_id=sid,
                     coverage_verified=True,observed_at=stamp.isoformat(),
                     quantity=held,available_quantity=available)
            ctx["position"]=pos
            audit.update(status="account_verified",mode_evidence_id=mode["evidence_id"],
                         quantity=held,available_quantity=available,
                         equity=str(equity),committed=str(committed),daily_realized_pnl=str(pnl))
            if reference.instrument_type=="stock":
                proof=evidence.get("stock_execution")
                if (_bound(proof,self.account,sid,now)
                        and proof.get("reference_id")==reference.evidence_id
                        and proof.get("instrument")==reference.contract.instrument
                        and _label(proof.get("provider_instrument_id"))
                        and proof.get("session_kind")==reference.session_kind
                        and utc(datetime.fromisoformat(proof["session_start"]))==reference.session_start
                        and utc(datetime.fromisoformat(proof["session_end"]))==reference.session_end):
                    audit["stock_execution"]=dict(proof)
            if self.read_trade_state is not None:
                try:
                    history_kwargs=dict(closed_costs=evidence.get("closed_trade_costs"))
                    if reference.instrument_type=="stock" and "stock_history" in evidence:
                        history_kwargs["stock_history"]=evidence["stock_history"]
                    if "lot_evidence" in evidence:
                        history_kwargs["lot_evidence"]=evidence["lot_evidence"]
                    history=self.read_trade_state(reference,snapshot,now,**history_kwargs)
                    profile=state_profile(history,reference,now,"hold" if held else "entry")
                    if (profile is None or history["snapshot_id"]!=sid
                            or history["quantity"]!=held):
                        raise ValueError("Trade history disagrees with reconciled holdings")
                    ctx["trade_state"]=history
                    audit["trade_state_status"]="verified"
                    audit["trade_state_id"]=history["evidence_id"]
                except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation,
                        RuntimeError,OSError,sqlite3.Error):
                    audit["trade_state_status"]="unknown"
            rule=evidence.get("rule")
            if (requested_costs is not None and isinstance(rule,dict) and
                    (not isinstance(rule.get("profile"),dict) or
                     rule["profile"].get("costs")!=requested_costs.record())):
                audit["budget_status"]="selected_rule_cost_alternative_mismatch"
                rule=None
            if isinstance(rule,dict):
                ctx["rule"]=rule
            # A separately authorized overnight scope must identify this
            # instrument. A label alone in a feed payload is not approval.
            overnight=evidence.get("overnight")
            if reference.instrument_type=="stock" and overnight is not None:
                if (_bound(overnight,self.account,sid,now)
                        and overnight.get("instrument")==reference.contract.instrument):
                    ctx["overnight_authorization_id"]=overnight["evidence_id"]
            if held:
                proof=evidence.get("hold_state")
                if (isinstance(rule,dict) and proof is not None
                        and _bound(proof,self.account,sid,now)
                        and proof.get("reference_id")==reference.evidence_id
                        and proof.get("instrument")==reference.contract.instrument
                        and type(proof.get("quantity")) is int and proof["quantity"]==held
                        and proof.get("profile")==rule.get("profile")
                        and isinstance(proof.get("profile"),dict)):
                    pos.update(hold_profile=proof["profile"],
                               hold_profile_evidence_id=proof["evidence_id"])
                audit["budget_status"]="holding_review_not_entry"
                return ctx
            if kind=="fmp" and isinstance(evidence.get("admission"),dict):
                ctx["admission"]=evidence["admission"]
            if not isinstance(rule,dict) or not isinstance(rule.get("profile"),dict):
                if audit["budget_status"]!="selected_rule_cost_alternative_mismatch":
                    audit["budget_status"]="selected_rule_missing"
                return ctx
            cost=rule["profile"]["costs"]
            costs=CostEstimate(cost["version"],cost["quantity"],cost["fees"],
                               cost["slippage"],cost["allocated_operating"])
            if costs.record()!=cost:
                audit["budget_status"]="rule_cost_mismatch"
                return ctx
            funds=evidence.get("funds")
            if not _bound(funds,self.account,sid,now) or funds.get("currency")!="USD":
                audit["budget_status"]="available_funds_unverified"
                return ctx
            cash=_money(funds["available_funds"])
            if costs.total<fees:
                audit["budget_status"]="forecast_costs_below_verified_fees"
                return ctx
            # The entry budget covers the exact candidate, not an invented
            # maximum. Use the larger verified cost amount for pre-screening.
            debit=reference.ask*reference.contract.multiplier*costs.quantity
            reserve=max(costs.total,fees)
            needed=debit+reserve
            risk=self.warren.assess(equity,committed,debit,daily_realized_pnl=pnl,fees=reserve)
            audit.update(funds_evidence_id=funds["evidence_id"],
                         available_funds=str(cash),proposed_quantity=costs.quantity,
                         proposed_purchase_plus_costs=str(needed),
                         risk_screen_approved=risk.approved,risk_screen_reason=risk.reason)
            if self.warren.suspension is not None:
                blocked=self.warren.suspension.entry_block_reason(now)
                if blocked:
                    audit.update(budget_status="risk_suspension",risk_screen_approved=False,
                                 risk_screen_reason=str(blocked))
                    ctx["entry_budget"]="0"
                    return ctx
            if not risk.approved or cash<needed:
                audit["budget_status"]="risk_rejected" if not risk.approved else "insufficient_funds"
                ctx["entry_budget"]="0"
                return ctx
            # Joe independently checks this amount against the actual current
            # forecast quantity, costs and displayed liquidity.
            ctx["entry_budget"]=str(needed)
            audit["budget_status"]="candidate_funded_and_risk_screened"
            return ctx
        except (KeyError,TypeError,ValueError,AttributeError,InvalidOperation,OverflowError,
                RuntimeError,OSError,sqlite3.Error):
            # A failed account read must not stop capture/learning or invent
            # spendable funds. Preserve a verified position if one exists.
            audit["status"]="decision_context_incomplete"
            audit["budget_status"]="unknown"
            ctx.pop("entry_budget",None)
            return ctx
