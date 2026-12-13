"""Non-executable Warren review of persisted Joe proposals.

The trusted host supplies independent account, mode, quote and ownership readers.
A successful review is diagnostic only; the supervised execution runtime must
independently authorize and repeat all checks. No order packets are emitted.
"""
from datetime import timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re

from agents.agent_03_warren.risk import Warren
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.approved_paper_execution import fresh, number, snapshot_id
from midas_core.execution_mode import ExecutionMode, require_paper_mode
from midas_core.joe_baseline_decisions import exact_quote
from midas_core.joe_observation_bridge import KIND as PROPOSAL_KIND
from midas_core.launch_ledger import encode
from midas_core.session_calendar import ET, in_core_session

KIND = "joe_warren_review"


def review(db, decision_id, *, now, suspension, read_snapshot, read_verified_account_mode,
           read_quote, owned_quantity, stopped, provenance="paper_sandbox"):
    """Review one stored candidate using independently supplied current evidence.

    The shared suspension ledger is mandatory. A positive Warren decision
    is not permission to trade; no authorization callback is accepted here.
    Persist only the review outcome, not the account ID or order material.
    """
    if (now.utcoffset() is None or not isinstance(decision_id, str) or not decision_id
            or provenance not in ("paper_sandbox", "synthetic")):
        raise ValueError("Explicit decision identity, clock and provenance required")
    if not isinstance(suspension, AnomalySuspension):
        raise ValueError("Shared persistent suspension required")
    if db.in_transaction:
        raise ValueError("Independent ledger transaction required")
    now = now.astimezone(timezone.utc)
    day = now.astimezone(ET).date().isoformat()
    rows = [json.loads(r[0]) for r in db.execute(
        "SELECT payload FROM launch WHERE day=? AND kind=?", (day, PROPOSAL_KIND))]
    matches = [r for r in rows if r["proposal"]["decision"]["id"] == decision_id
               and r["provenance"] == provenance]
    if len(matches) != 1:
        raise ValueError("Expected exactly one persisted proposal")
    row = matches[0]
    proposal = row["proposal"]
    decision = proposal["decision"]
    action = decision["action"]
    result = dict(decision_id=decision_id, provenance=provenance, action=action,
                  reviewed_at=now.isoformat(), risk_approved=False,
                  order_authorized=False, research_only=True, reason="unverified",
                  risk_id=None, snapshot_id=None)

    def assess():
        if (row.get("order_authorized") is not False
                or proposal.get("order_authorized") is not False
                or proposal.get("research_only") is not True
                or proposal.get("provenance") != provenance
                or decision.get("paper_only") is not True):
            raise ValueError("Invalid proposal boundary")
        if action not in ("enter", "exit"):
            return "not_an_order_proposal"
        if row.get("position_coverage_verified") is not True:
            return "position_coverage_unverified"
        fresh(decision["timestamp"], now)
        if not in_core_session(now):
            return "outside_core_session"
        if stopped() is not False:
            return "operation_stopped_or_unverified"
        snapshot = read_snapshot()
        account = snapshot["account"]
        if not isinstance(account, str) or not account.strip():
            return "missing_account"
        require_paper_mode(ExecutionMode.PAPER, read_verified_account_mode(account))
        fresh(snapshot["observed_at"], now)
        if (snapshot["ownership_verified"] is not True
                or type(snapshot["open_order_count"]) is not int
                or snapshot["open_order_count"] != 0):
            return "account_coverage_unverified"
        equity, committed, pnl, fees = (number(snapshot[k]) for k in
            ("equity", "committed", "daily_realized_pnl", "fees"))
        if equity <= 0 or committed < 0 or fees < 0:
            return "invalid_account_values"
        contract = proposal["contract_id"]
        if not isinstance(contract, str) or not re.fullmatch(
                rf"SPY{day[2:].replace('-', '')}[CP][0-9]{{8}}", contract):
            return "invalid_same_day_contract"
        qty = proposal["quantity"]
        if type(qty) is not int or qty != 1:
            return "invalid_baseline_quantity"
        positions = {}
        for pos in snapshot["positions"]:
            symbol = pos["contract_id"].replace(" ", "")
            held, available = pos["quantity"], pos["available_quantity"]
            if (symbol in positions or pos["account"] != account or type(held) is not int
                    or type(available) is not int or not 0 <= available <= held or held <= 0
                    or owned_quantity(symbol) != held):
                return "position_ownership_unverified"
            positions[symbol] = available
        closing = action == "exit"
        if closing and positions.get(contract, 0) < qty:
            return "no_verified_closing_quantity"
        if not closing and positions:
            return "existing_position_requires_review"
        price = exact_quote(read_quote(contract), contract, now, "bid" if closing else "ask", qty)
        if price is None or price != number(proposal["reference_limit_price"]):
            return "quote_changed_or_unverified"
        sid = snapshot_id(snapshot)
        # Use the existing Webull capital gate, but a distinct diagnostic identity
        # and marker ensure this is not a usable execution order or approval.
        order = dict(order_id=decision_id+"/research-risk-only", contract_id=contract,
                     side="sell_to_close" if closing else "buy_to_open", quantity=qty,
                     order_type="limit", time_in_force="day", limit_price=str(price),
                     execution_origin="webull_paper", research_only=True, paper_only=True,
                     snapshot_id=sid)
        risk_id = decision_id+"/research-warren/"+hashlib.sha256(
            (sid+now.isoformat()).encode()).hexdigest()[:20]
        risk = Warren(suspension=suspension).record(risk_id, now.isoformat(), decision_id,
            order, equity, committed, 0 if closing else price*qty*100,
            daily_realized_pnl=pnl, fees=fees,
            held_quantity=positions[contract] if closing else None,
            capital_evidence=snapshot.get("capital_evidence"))
        result.update(risk_id=risk_id, snapshot_id=sid, risk_approved=risk["approved"] is True)
        return risk["reason"]

    try:
        result["reason"] = assess()
    except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation, OSError):
        result.update(risk_approved=False, reason="independent_evidence_unavailable")
    # Never reuse an earlier successful diagnostic if new risk evidence arrives.
    with db:
        db.execute("INSERT INTO launch VALUES (?,?,?,?)",
                   (day, KIND, now.isoformat(), encode(result)))
    return result
