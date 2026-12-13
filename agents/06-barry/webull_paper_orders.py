"""Barry's approved single-leg option orders on Webull PaperTrade."""
from functools import wraps
import hashlib
import inspect
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from midas_core.webull_paper import create_trade_client, paper_request, _open_order_count
from midas_core.recovery_lock import exclusive_operation
from midas_core.order_status import classify_order_status
from midas_core.option_quotes import quote_status, read_option_quote

if __package__:
    from .barry import execute_paper
else:
    from barry import execute_paper


def _amount(value, label):
    try:
        amount = Decimal(str(value))
    except (ValueError, InvalidOperation):
        amount = None
    if amount is None or not amount.is_finite():
        raise ValueError(f"Invalid {label}")
    return amount


def _option_payload(order, client_id):
    """Decode an OCC contract symbol so Felix and the broker use the same contract."""
    contract = re.fullmatch(r"([A-Z][A-Z0-9.]{0,5}) *(\d{6})([CP])(\d{8})", order["contract_id"])
    if not contract:
        raise ValueError("Webull requires an OCC option contract_id")
    symbol, expiry, right, strike = contract.groups()
    expiration = date.fromisoformat(f"20{expiry[:2]}-{expiry[2:4]}-{expiry[4:]}")
    quantity = order["quantity"]
    limit = _amount(order.get("limit_price"), "limit price")
    if (type(quantity) is not int or quantity < 1 or limit <= 0 or int(strike) == 0
            or order["order_type"] != "limit" or order["time_in_force"] != "day"):
        raise ValueError("A positive day limit option order is required")
    sides = {"buy_to_open": "BUY", "sell_to_close": "SELL"}
    if order["side"] not in sides:
        raise ValueError("Unsupported option side")
    common = {"market": "US", "instrument_type": "OPTION", "symbol": symbol,
              "side": sides[order["side"]], "quantity": str(quantity)}
    leg = {**common, "option_expire_date": expiration.isoformat(),
           "strike_price": str(Decimal(strike).scaleb(-3)),
           "option_type": "CALL" if right == "C" else "PUT"}
    return {**common, "client_order_id": client_id, "combo_type": "NORMAL",
            "order_type": "LIMIT", "limit_price": format(limit, "f"), "time_in_force": "DAY",
            "entrust_type": "QTY", "option_strategy": "SINGLE", "legs": [leg],
            "position_intent": order["side"].upper()}


def _exclusive(method):
    @wraps(method)
    def operation(self, *args, **kwargs):
        with exclusive_operation(self._database):
            return method(self, *args, **kwargs)
    return operation


class WebullPaperOrders:
    """Use a shared on-disk journal for submission claims and recovery by Joe order ID."""

    def __init__(self, account_id, database_path, *, execution_authority=None):
        if not account_id or not database_path or str(database_path) == ":memory:":
            raise ValueError("A paper account and durable database path are required")
        self.__execution_authority = execution_authority
        self._account_id = account_id
        self._account_key = hashlib.sha256(account_id.encode()).hexdigest()
        self._database = database_path
        self._client = create_trade_client(os.getenv("WEBULL_APP_KEY"), os.getenv("WEBULL_APP_SECRET"))
        self._orders = self._client.order_v3
        from midas_core.paper_recovery import migrate
        migrate(self._database)

    def submit(self, *args, **kwargs):
        raise ValueError("External approval records cannot reach the broker; use the authorized local runtime")

    def owned_quantity(self, contract):
        with closing(sqlite3.connect(self._database)) as db:
            rows = db.execute("""SELECT s.side,t.detail FROM paper_terminal_evidence t JOIN paper_order_terms s
                USING(account_key,order_id) WHERE t.account_key=? AND replace(s.contract,' ','')=?""",
                (self._account_key,contract)).fetchall()
        return sum((1 if side == "buy_to_open" else -1)*int(_amount(json.loads(raw)["filled_quantity"],"fill"))
                   for side,raw in rows)

    @_exclusive
    def _submit_approved(self, execution_id, timestamp, order, validation, risk_decision, *, authority, before_claim, before_place):
        """Preview and place once. Recover an uncertain placement with status(order_id)."""
        if self.__execution_authority is None or authority is not self.__execution_authority:
            raise ValueError("A bound local runtime authority is required")
        if order.get("execution_origin") != "webull_paper":
            raise ValueError("Unauthorized execution origin cannot reach the broker")
        if order.get("paper_only") is not True or order.get("paper_account_id") != self._account_id:
            raise ValueError("The paper intent must name this exact account")
        if (risk_decision.get("approved") is not True or validation.get("valid") is not True
                or risk_decision.get("paper_only") is not True or validation.get("paper_only") is not True):
            raise ValueError("Explicit paper approval from Warren and Felix is required")
        decision_id = order.get("joe_decision_id")
        if (not decision_id or risk_decision.get("input_ids") != [decision_id, order["order_id"]]
                or validation.get("input_ids") != [order["order_id"], risk_decision["id"]]):
            raise ValueError("Joe, Warren and Felix records must belong to the same approval chain")
        execution = execute_paper(execution_id, timestamp, order, validation, risk_decision)
        fingerprint = execution["order_fingerprint"]
        if order.get("order_fingerprint") != fingerprint:
            raise ValueError("Joe's order fingerprint does not match")
        client_id = fingerprint[:32]
        payload = _option_payload(order, client_id)
        with closing(sqlite3.connect(self._database)) as db:
            if db.execute("SELECT 1 FROM webull_paper_submissions WHERE account_key=? AND order_id=?",
                          (self._account_key, order["order_id"])).fetchone():
                raise ValueError("Order already claimed. Reconcile before taking action")
        if any(r.get("resolved") is not True or classify_order_status(r["detail"]["status"]) != "terminal"
               for r in self._reconcile_locked()):
            raise ValueError("An earlier paper claim requires reconciliation")
        if _open_order_count(self._orders, self._account_id):
            raise ValueError("Account has open orders")
        preview = paper_request("preview", self._orders.preview_order, self._account_id, [payload])
        if not isinstance(preview, dict):
            raise RuntimeError("Missing paper order preview")
        if preview.get("currency", "USD") != "USD":
            raise ValueError("Paper preview must be priced in USD")
        cost = _amount(preview.get("estimated_cost"), "preview cost")
        fee = _amount(preview.get("estimated_transaction_fee"), "preview fee")
        approved_cost = _amount(risk_decision["proposed_cost"], "approved cost")
        approved_fee = _amount(risk_decision["fees"], "approved fee")
        if fee < 0 or fee > approved_fee:
            raise ValueError("Preview fee outside Warren approval")
        if order["side"] == "buy_to_open":
            premium = Decimal(payload["limit_price"]) * order["quantity"] * 100
            if premium > approved_cost or cost <= 0 or cost > approved_cost + approved_fee:
                raise ValueError("Order cost outside Warren approval")

        before_claim()
        quote = read_option_quote(self._client, order["contract_id"])
        # Check after acquiring the writer lock so lock contention cannot age out the quote.
        with closing(sqlite3.connect(self._database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            before_place()
            status = quote_status(quote)
            if status != "fresh":
                raise ValueError(f"Paper option order blocked: {status}")
            try:
                db.execute("INSERT INTO webull_paper_submissions VALUES (?, ?, ?, ?)",
                           (self._account_key, order["order_id"], fingerprint, client_id))
                db.execute("INSERT INTO paper_order_terms VALUES (?,?,?,?,?)",
                           (self._account_key, order["order_id"], order["contract_id"], order["side"], order["quantity"]))
                db.execute("INSERT INTO paper_approval_evidence VALUES (?,?,?,?)",
                           (self._account_key,order["order_id"],timestamp,json.dumps(
                           {"joe_decision_id":order["joe_decision_id"],"fingerprint":fingerprint,
                            "snapshot_id":order.get("snapshot_id"),"risk_id":risk_decision["id"],
                            "validation_id":validation["id"],"execution_id":execution_id,
                            "approved_at":timestamp,
                            "intent":{k:v for k,v in order.items() if k!="paper_account_id"},
                            "risk_inputs":risk_decision["input_ids"],"validation_inputs":validation["input_ids"],
                            "execution_inputs":execution["input_ids"],"jones_ids":order.get("jones_ids",[]),
                            "prediction_ids":order.get("prediction_ids",[])},sort_keys=True)))
            except sqlite3.IntegrityError:
                raise ValueError("Order already claimed. Reconcile its status before taking action") from None
        before_place()
        if quote_status(quote) != "fresh":
            raise ValueError("Claim retained; quote expired before placement")
        ack = paper_request("placement", self._orders.place_order, self._account_id, [payload])
        self._check_ack(ack, client_id)
        self._record_ack(order["order_id"])
        return {**execution, "client_order_id": client_id, "option_quote": quote, "estimated_cost": str(cost),
                "estimated_transaction_fee": str(fee), "environment": "Webull PaperTrade sandbox"}

    def open_order_count(self):
        return _open_order_count(self._orders, self._account_id)

    def _record_ack(self, order_id):
        with closing(sqlite3.connect(self._database)) as db, db:
            db.execute("INSERT OR IGNORE INTO paper_broker_ack VALUES (?,?,?)",
                       (self._account_key, order_id, datetime.now(timezone.utc).isoformat()))

    @staticmethod
    def _check_ack(response, client_id):
        if not isinstance(response, dict) or response.get("client_order_id") != client_id:
            raise RuntimeError("Unconfirmed paper order acknowledgement. Reconcile via status")

    def historical_order(self, order_id, *, start_time, end_time):
        """Read historical evidence only; never acknowledge, release or replay a claim."""
        for stamp in (start_time, end_time):
            if not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", stamp):
                raise ValueError("Explicit UTC millisecond timestamps required")
            datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if start_time > end_time:
            raise ValueError("Invalid history window")
        with closing(sqlite3.connect(self._database)) as db:
            row = db.execute("SELECT client_id FROM webull_paper_submissions WHERE account_key=? AND order_id=?",
                             (self._account_key, order_id)).fetchone()
        if row is None:
            raise ValueError("Unknown paper order for this account")
        method = getattr(self._orders, "list_order_history", None)
        try:
            inspect.signature(method).bind(self._account_id, start_time=start_time,
                                           end_time=end_time, pagination_key=None)
        except (TypeError, ValueError):
            raise RuntimeError("Installed Webull SDK does not support current history API") from None
        cursor = None
        seen = set()
        matches = []
        # Bounded diagnostic: an incomplete scan is an error, not absence.
        for _ in range(30):
            page = paper_request("order history", method,
                                 self._account_id, start_time=start_time,
                                 end_time=end_time, pagination_key=cursor)
            if not isinstance(page, dict) or not isinstance(page.get("data"), list):
                raise RuntimeError("Unexpected paper order history response")
            if page.get("account_id", self._account_id) != self._account_id:
                raise RuntimeError("Order history account mismatch")
            for group in page["data"]:
                if not isinstance(group, dict) or not isinstance(group.get("orders"), list):
                    raise RuntimeError("Missing historical order details")
                if group.get("account_id", self._account_id) != self._account_id:
                    raise RuntimeError("Order history account mismatch")
                for item in group["orders"]:
                    if not isinstance(item, dict) or item.get("account_id", self._account_id) != self._account_id:
                        raise RuntimeError("Invalid historical order account or detail")
                    if item.get("client_order_id") == row[0]:
                        if not item.get("status"):
                            raise RuntimeError("Missing historical order status")
                        matches.append({k: item[k] for k in ("client_order_id", "status", "quantity",
                                        "filled_quantity", "filled_price", "order_id") if k in item})
            cursor = page.get("pagination_key")
            if cursor is None or cursor == "":
                if page.get("has_next") not in (None, False):
                    raise RuntimeError("Incomplete order history")
                if len(matches) > 1:
                    raise RuntimeError("Ambiguous historical order match")
                return {"found": bool(matches), "detail": matches[0] if matches else None,
                        "authorizes_release": False}
            if not isinstance(cursor, str) or cursor in seen:
                raise RuntimeError("Invalid order history pagination key")
            seen.add(cursor)
        raise RuntimeError("Order history page limit reached")

    def status(self, order_id):
        with closing(sqlite3.connect(self._database)) as db:
            row = db.execute("SELECT s.client_id,t.contract,t.side FROM webull_paper_submissions s LEFT JOIN paper_order_terms t USING(account_key,order_id) WHERE s.account_key=? AND s.order_id=?",
                             (self._account_key, order_id)).fetchone()
        if row is None:
            raise ValueError("Unknown paper order for this account")
        client_id = row[0]
        detail = paper_request("status", self._orders.get_order_detail, self._account_id, client_id)
        items = detail.get("orders") if isinstance(detail, dict) else None
        if not isinstance(items, list) or len(items) != 1:
            raise RuntimeError("Expected one paper order detail")
        item = items[0]
        self._check_ack(item, client_id)
        if not item.get("status"):
            raise RuntimeError("Missing paper order status")
        if any(row.get("account_id", self._account_id) != self._account_id for row in (detail, item)):
            raise RuntimeError("Order detail account mismatch")
        self._record_ack(order_id)
        if row[1]:
            expected = row[1].replace(" ","")
            supplied = item.get("contract_id")
            if supplied is not None and (not isinstance(supplied,str) or supplied.replace(" ","") != expected):
                raise RuntimeError("Broker contract contradicts the journal")
            if item.get("position_intent",row[2].upper()) != row[2].upper():
                raise RuntimeError("Broker position intent contradicts the journal")
            if item.get("side", "BUY" if row[2]=="buy_to_open" else "SELL") != ("BUY" if row[2]=="buy_to_open" else "SELL"):
                raise RuntimeError("Broker side contradicts the journal")
        fields = ("quantity", "order_id", "filled_time", "fees", "status", "client_order_id", "filled_quantity", "filled_price", "commission")
        return {field: item[field] for field in fields if field in item}

    @_exclusive
    def cancel(self, order_id):
        current = self.status(order_id)
        if classify_order_status(current["status"]) == "open":
            client_id = current["client_order_id"]
            ack = paper_request("cancel", self._orders.cancel_order, self._account_id, client_id)
            self._check_ack(ack, client_id)
            return self.status(order_id)
        return current

    @_exclusive
    def resolve_claim_not_placed(self, order_id, *, actor, evidence):
        """Operator attestation after exclusive shutdown and authoritative broker confirmation.

        Preserve the original claim forever; never allow reuse of its order ID.
        """
        from midas_core.paper_recovery import resolve_submission_locked
        resolve_submission_locked(self._database, self._account_key, order_id, actor, evidence)

    @_exclusive
    def reconcile_submissions(self):
        return self._reconcile_locked()

    def _reconcile_locked(self):
        """Read broker status for every durable claim; never place or cancel orders."""
        with closing(sqlite3.connect(self._database)) as db:
            rows = db.execute(
                "SELECT s.order_id FROM webull_paper_submissions s WHERE s.account_key=? AND NOT EXISTS (SELECT 1 FROM paper_claim_resolution r WHERE r.account_key=s.account_key AND r.order_id=s.order_id) AND NOT EXISTS (SELECT 1 FROM paper_terminal_evidence t WHERE t.account_key=s.account_key AND t.order_id=s.order_id) ORDER BY s.order_id",
                (self._account_key,)).fetchall()
        results = []
        for (order_id,) in rows:
            try:
                detail = self.status(order_id)
                key = (self._account_key, order_id)
                status = detail["status"]
                if classify_order_status(status) == "unknown":
                    results.append({"order_id":order_id,"resolved":False,"raw_status":status,"error_type":"unknown_status"})
                    continue
                with closing(sqlite3.connect(self._database)) as db, db:
                    terms = db.execute("SELECT quantity FROM paper_order_terms WHERE account_key=? AND order_id=?", key).fetchone()
                    prior = db.execute("SELECT detail FROM paper_observed_detail WHERE account_key=? AND order_id=?", key).fetchone()
                    qty = _amount(detail.get("filled_quantity"), "filled quantity")
                    if qty < 0 or qty != qty.to_integral_value() or (terms and qty > terms[0]):
                        raise ValueError("Impossible fill quantity")
                    if prior and qty < _amount(json.loads(prior[0])["filled_quantity"], "prior fill"):
                        raise ValueError("Fill quantity decreased")
                    if qty and _amount(detail.get("filled_price"), "filled price") <= 0:
                        raise ValueError("Missing positive fill price")
                    if detail.get("quantity") is not None and terms and _amount(detail["quantity"], "quantity") != terms[0]:
                        raise ValueError("Order quantity mismatch")
                    if status == "FILLED" and (not terms or qty != terms[0]):
                        raise ValueError("Full fill must match the journal quantity")
                    if status == "PARTIAL_FILLED" and (not terms or not 0 < qty < terms[0]):
                        raise ValueError("Invalid partial fill")
                    if qty and not terms:
                        raise ValueError("Legacy claim needs contract and quantity reconciliation")
                    if status == "FAILED" and qty:
                        raise ValueError("Failed order has fills")
                    encoded = json.dumps(detail, sort_keys=True)
                    db.execute("INSERT OR REPLACE INTO paper_observed_detail VALUES (?,?,?)", (*key, encoded))
                    if classify_order_status(status) == "terminal":
                        db.execute("INSERT INTO paper_terminal_evidence VALUES (?,?,?,?)",
                                   (*key, encoded, datetime.now(timezone.utc).isoformat()))
                results.append({"order_id": order_id, "detail": detail, "resolved": True})
            except Exception as exc:
                results.append({"order_id": order_id, "resolved": False,
                                "error_type": type(exc).__name__})
        return results
