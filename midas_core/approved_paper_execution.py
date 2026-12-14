"""Prepare paper approvals from independently configured local readers.

There is deliberately no CLI or default placement configuration. The operator
must authorize a runtime and supply verified sources. A caller can supply only
a decision ID. Feed payloads, replay orders and external approval records do not
populate those sources.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from importlib import import_module
from midas_core.session_calendar import ET, in_core_session
from midas_core.orders import order_fingerprint
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.execution_mode import ExecutionMode, require_paper_mode

joe = import_module("agents.05-trader-joe.joe")
felix = import_module("agents.15-felix.felix")
Warren = import_module("agents.agent_03_warren.risk").Warren

# Supervised paper-test policy (owner approved Dec 14, 2026).
# A trusted reader must attest to an approved bounded test protocol,
# tested entry/exit/duplicate prevention/reconciliation with supervision,
# an explicitly authorized isolated sandbox baseline (old claims preserved),
# and documented conservative cost estimates. No prior broker round trip
# or profitability proof is required. These are not live-trading attestations.
REQUIRED_CHECKS = (
    "supervised_session", "supervised_test_protocol_approved", "paper_lifecycle_test_ready",
    "option_permission", "account_reconciled", "current_sandbox_lineage_complete",
    "position_coverage", "market_data_verified", "risk_readers_verified",
    "capital_verified", "conservative_paper_costs_documented", "manual_controls_verified",
)


def verify_readiness(read, account, key, now, *, clock=None):
    """Only a trusted local reader can attest to the supervised launch gates.

    A diagnostic, Telegram receipt, queue payload or stored proposal is never
    accepted as a source. Re-evaluate before claim and again before placement.
    """
    if not callable(read):
        raise ValueError("Missing supervised readiness reader")
    proof = read(account, key)
    if (type(proof) is not dict or proof.get("paper_only") is not True
            or proof.get("account") != account or proof.get("decision_id") != key
            or not isinstance(proof.get("observed_at"), str)
            or any(proof.get(field) is not True for field in REQUIRED_CHECKS)):
        raise ValueError("Incomplete supervised readiness")
    fresh(proof["observed_at"], clock() if clock is not None else now)


def fresh(value, now):
    stamp = datetime.fromisoformat(value)
    if now.utcoffset() is None or stamp.utcoffset() is None or not 0 <= (now-stamp).total_seconds() <= 5:
        raise ValueError("Stale, future or unzoned paper evidence")
    return stamp


def number(value):
    d = Decimal(str(value))
    if not d.is_finite():
        raise ValueError("Nonfinite account evidence")
    return d


def material(snapshot):
    fields = {k:snapshot[k] for k in ("account", "equity", "committed", "daily_realized_pnl", "fees",
                                    "positions", "ownership_verified", "open_order_count")}
    fields["capital_evidence"] = snapshot.get("capital_evidence")
    return fields


def snapshot_id(snapshot):
    fields = {**material(snapshot),"observed_at":snapshot["observed_at"]}
    return hashlib.sha256(json.dumps(fields,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


class PaperDecisionRuntime:
    @classmethod
    def for_supervised_paper_account(cls, account_id, journal, *, readiness_sources,
                                     **trusted_readers):
        """Wire explicitly configured trusted evidence sources to paper execution."""
        from midas_core.readiness_evidence import ReadinessEvidence
        if "read_readiness" in trusted_readers:
            raise ValueError("Supervised readiness reader cannot be overridden")
        clock = trusted_readers.get("clock", lambda: datetime.now(timezone.utc))
        return cls.for_paper_account(
            account_id, journal, read_readiness=ReadinessEvidence(readiness_sources, clock=clock),
            **trusted_readers)

    @classmethod
    def for_paper_account(cls, account_id, journal, *, verify_owner=None, **trusted_readers):
        if verify_owner is not None:
            raise ValueError("Use the separate authenticated manual hold procedure")
        adapter = import_module("agents.06-barry.webull_paper_orders").WebullPaperOrders
        authority = object()
        from midas_core.webull_paper import select_paper_account
        broker = adapter(account_id,journal,execution_authority=authority)
        def verify_account_mode(requested_account):
            if requested_account != account_id:
                raise ValueError("Paper account identity mismatch")
            account = select_paper_account(broker._client, requested_account)
            if account.get("account_id") != requested_account:
                raise ValueError("Sandbox account identity mismatch")
            return ExecutionMode.PAPER
        if "read_verified_account_mode" in trusted_readers:
            raise ValueError("Production paper account verifier cannot be overridden")
        return cls(broker, authority=authority,
                   suspension=AnomalySuspension(journal),
                   read_verified_account_mode=verify_account_mode, **trusted_readers)

    def __init__(self, broker, *, authority, read_decision, read_snapshot, authorized, stopped, suspension,
                 clock=lambda: datetime.now(timezone.utc), requested_mode=ExecutionMode.PAPER,
                 read_verified_account_mode=None, read_readiness=None):
        if not isinstance(suspension, AnomalySuspension):
            raise ValueError("Persistent anomaly suspension ledger required")
        self.suspension = suspension
        self.__authority = authority
        self._requested_mode = requested_mode
        self._read_verified_account_mode = read_verified_account_mode
        self._read_readiness = read_readiness
        self.broker, self.read_decision, self.read_snapshot = broker, read_decision, read_snapshot
        self.authorized, self.stopped, self.clock = authorized, stopped, clock

    def _gates(self, key, now):
        if self._read_verified_account_mode is None:
            raise ValueError("Independent account mode verification required")
        require_paper_mode(self._requested_mode,
                           self._read_verified_account_mode(self.broker._account_id))
        if self.stopped() is not False or self.authorized(self.broker._account_id,key) is not True:
            raise ValueError("Paper operation stopped or not authorized")
        if not in_core_session(now):
            raise ValueError("Outside verified SPY core session")
        verify_readiness(self._read_readiness, self.broker._account_id, key, now, clock=self.clock)
        if (not in_core_session(self.clock()) or self.stopped() is not False
                or self.authorized(self.broker._account_id, key) is not True):
            raise ValueError("Paper operation stopped or not authorized after readiness read")

    def execute(self, decision_id):
        if not isinstance(decision_id,str) or not decision_id.strip():
            raise ValueError("A trusted decision ID is required")
        now = self.clock()
        self._gates(decision_id,now)
        packet = self.read_decision(decision_id)
        snapshot = self.read_snapshot(packet["snapshot_id"])
        now = self.clock()
        fresh(snapshot["observed_at"],now)
        receipt = fresh(packet["timestamp"],now)
        sid = snapshot_id(snapshot)
        account = self.broker._account_id
        if (packet["id"] != decision_id or packet["snapshot_id"] != sid or
                packet["paper_account_id"] != account or snapshot["account"] != account or
                packet["origin"] != "forward_paper" or packet["paper_only"] is not True or
                snapshot["ownership_verified"] is not True or
                type(snapshot["open_order_count"]) is not int or snapshot["open_order_count"] != 0 or
                datetime.fromisoformat(snapshot["observed_at"]) > receipt):
            raise ValueError("Decision and verified account snapshot do not match")
        contract = packet["contract_id"]
        occ = re.fullmatch(r"SPY *(\d{6})([CP])(\d{8})",contract)
        if not occ or occ[1] != now.astimezone(ET).strftime("%y%m%d"):
            raise ValueError("Expected same-day SPY contract")
        quantity = packet["quantity"]
        action = packet["action"]
        if action not in ("enter","exit") or type(quantity) is not int or quantity <= 0:
            raise ValueError("Unsupported action or quantity")
        price, fee = number(packet["limit_price"]), number(snapshot["fees"])
        if price <= 0 or fee < 0:
            raise ValueError("Invalid proposed price or fee")
        if number(snapshot["equity"]) <= 0 or number(snapshot["committed"]) < 0:
            raise ValueError("Invalid broker account values")
        positions = {}
        for pos in snapshot["positions"]:
            symbol = pos["contract_id"].replace(" ","")
            held, available = pos["quantity"], pos["available_quantity"]
            if (symbol in positions or type(held) is not int or type(available) is not int or
                    not 0 <= available <= held or held <= 0 or pos["account"] != account or
                    self.broker.owned_quantity(symbol) != held):
                raise ValueError("Position ownership or closeable quantity is unverified")
            positions[symbol] = available
        contract = contract.replace(" ","")
        closing = action == "exit"
        if closing and positions.get(contract,0) < quantity:
            raise ValueError("No verified Midas quantity to close")
        evidence = {"review_id":sid, "paper_only":True, "paper_account_id":account, "contract_id":contract,
                    "available_quantity":positions.get(contract,0)}
        decision = joe.record_decision(decision_id,packet["timestamp"],action,packet["reason"],packet["rules_version"],
                        packet["prediction_ids"],packet["jones_ids"],"SPY",
                        **({"position_review_id":sid,"position_evidence":evidence} if closing else {}))
        order = joe.create_order_intent(dict(order_id=decision_id+"/order",contract_id=contract,
            quantity=quantity,limit_price=str(price),side="sell_to_close" if closing else "buy_to_open",
            order_type="limit",time_in_force="day",execution_origin="webull_paper",paper_account_id=account,
            prediction_ids=list(packet["prediction_ids"]),jones_ids=list(packet["jones_ids"]),
            snapshot_id=sid,snapshot_at=snapshot["observed_at"]), decision, suspension=self.suspension)
        def recheck():
            check = self.clock()
            self._gates(decision_id,check)
            check = self.clock()
            fresh(snapshot["observed_at"],check)
            fresh(packet["timestamp"],check)
            if not closing:
                try:
                    blocked = self.suspension.entry_block_reason(check)
                except Exception as exc:
                    raise ValueError("anomaly_state_unavailable") from exc
                if blocked:
                    raise ValueError(blocked)
        recheck()
        risk = Warren(suspension=self.suspension).record(decision_id+"/risk",now.isoformat(),decision_id,order,number(snapshot["equity"]),
                number(snapshot["committed"]),0 if closing else price*quantity*100,
                daily_realized_pnl=number(snapshot["daily_realized_pnl"]),fees=fee,
                held_quantity=positions[contract] if closing else None,
                capital_evidence=snapshot.get("capital_evidence"))
        if risk["approved"] is not True:
            raise ValueError(risk["reason"])
        validation = felix.validate_order(decision_id+"/validation",now.isoformat(),order,positions,[],risk)
        if validation["valid"] is not True:
            raise ValueError("Felix rejected order")
        def before_claim():
            new = self.read_snapshot(None)
            fresh(new["observed_at"],self.clock())
            if (datetime.fromisoformat(new["observed_at"]) < datetime.fromisoformat(snapshot["observed_at"]) or
                    material(new) != material(snapshot) or order["order_fingerprint"] != order_fingerprint(order)):
                raise ValueError("Account evidence changed after approval")
            recheck()
        return self.broker._submit_approved(decision_id+"/execution",now.isoformat(),order,validation,risk,
                                            authority=self.__authority, before_claim=before_claim, before_place=recheck)
