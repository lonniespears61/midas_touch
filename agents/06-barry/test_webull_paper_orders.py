import tempfile
import unittest
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from time import time_ns
from unittest.mock import Mock, patch

from webull_paper_orders import WebullPaperOrders

joe = import_module("agents.05-trader-joe.joe")
felix = import_module("agents.15-felix.felix")
Warren = import_module("agents.agent_03_warren.risk").Warren


def response(data, status=200):
    return Mock(status_code=status, json=Mock(return_value=data))


class WebullOrderTests(unittest.TestCase):
    def setUp(self):
        self.authority = object()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "paper.sqlite"
        factory = patch("webull_paper_orders.create_trade_client")
        self.sdk = factory.start().return_value.order_v3
        self.addCleanup(factory.stop)
        self.sdk.list_order_open.return_value = response({"data": []})
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        reader = patch("webull_paper_orders.read_option_quote")
        self.quote_reader = reader.start()
        self.addCleanup(reader.stop)
        self.quote_reader.side_effect = lambda client, contract: {
            "symbol": contract, "quote_time": time_ns() // 1_000_000, "delay_minutes": 0,
            "bid": "0.04", "ask": "0.05"}
        self.intent = {"order_id": "o1", "contract_id": "SPY270115C00500000",
                       "side": "buy_to_open", "quantity": 1, "order_type": "limit",
                       "limit_price": "0.05", "time_in_force": "day", "paper_account_id": "paper-test",
                       "execution_origin": "webull_paper"}
        self.approve()

    def approve(self):
        side = self.intent["side"]
        closing = side == "sell_to_close"
        held = self.intent["quantity"] if closing else None
        evidence = {"review_id": "fixture-review", "paper_only": True,
                    "paper_account_id": self.intent["paper_account_id"],
                    "contract_id": self.intent["contract_id"], "available_quantity": held}
        decision = joe.record_decision("d1", "t", "exit" if closing else "enter",
                                       "fixture", "test", ["c"], ["j"],
                                       **({"position_review_id": "fixture-review", "position_evidence": evidence} if closing else {}))
        self.order = joe.create_order_intent(self.intent, decision)
        premium = Decimal("0") if closing else Decimal(self.intent["limit_price"]) * self.intent["quantity"] * 100
        self.risk = Warren().record("r1", "t", decision["id"], self.order, 10000, 0, premium,
                                    capital_evidence=dict(authorized=100,uncommitted=100,buying_power=100,
                                                          held_risk=0,pending_risk=0,coverage_verified=True),
                                    fees=Decimal("0.25"), held_quantity=held)
        self.validation = felix.validate_order("v1", "t", self.order, {self.order["contract_id"]: held or 0}, [], self.risk)
        self.assertTrue(self.risk["approved"], self.risk["reason"])
        self.assertTrue(self.validation["valid"], self.validation["errors"])
        self.sdk.preview_order.return_value = response({"estimated_cost": str(premium + Decimal("0.25")),
                                                       "estimated_transaction_fee": "0.25"})
        self.cid = self.order["order_fingerprint"][:32]
        self.sdk.place_order.return_value = response({"client_order_id": self.cid, "order_id": "w1"})

    def submit(self):
        return self.broker._submit_approved("execution", "t", self.order, self.validation, self.risk,
                                            authority=self.authority,before_claim=lambda: None, before_place=lambda: None)

    def detail(self, status):
        return response({"orders": [{"client_order_id": self.cid, "status": status, "filled_quantity": "0"}]})

    def test_submit_observe_cancel_across_restart(self):
        record = self.submit()
        self.assertEqual(record["input_ids"], ["o1", "v1", "r1"])
        account, payload = self.sdk.place_order.call_args.args
        self.sdk.preview_order.assert_called_once_with(account, payload)
        self.assertEqual(account, "paper-test")
        self.assertEqual(payload[0]["position_intent"], "BUY_TO_OPEN")
        self.assertEqual(payload[0]["legs"], [{"symbol": "SPY", "market": "US", "instrument_type": "OPTION",
                                               "side": "BUY", "quantity": "1", "option_type": "CALL",
                                               "option_expire_date": "2027-01-15", "strike_price": "500.000"}])
        self.broker = WebullPaperOrders(account, self.path, execution_authority=self.authority)
        self.sdk.get_order_detail.side_effect = [self.detail("SUBMITTED"), self.detail("CANCELLED")]
        self.sdk.cancel_order.return_value = response({"client_order_id": self.cid})
        self.assertEqual(self.broker.cancel("o1")["status"], "CANCELLED")
        self.sdk.cancel_order.assert_called_once_with(account, self.cid)
        with self.assertRaisesRegex(ValueError, "claimed"):
            self.submit()
        self.sdk.place_order.assert_called_once()

    def test_public_record_submission_cannot_place(self):
        with self.assertRaisesRegex(ValueError, "External approval records"):
            self.broker.submit("execution","t",self.order,self.validation,self.risk)
        self.sdk.preview_order.assert_not_called()
        self.sdk.place_order.assert_not_called()

    def test_forged_authority_cannot_reach_preview(self):
        self.authority=object()
        with self.assertRaisesRegex(ValueError,"authority"):
            self.submit()
        self.sdk.preview_order.assert_not_called()

    def test_unjournaled_open_order_blocks_preview(self):
        self.sdk.list_order_open.return_value = response({"data": [{"orders": [{"client_order_id": "manual"}]}]})
        with self.assertRaisesRegex(ValueError, "open orders"):
            self.submit()
        self.sdk.preview_order.assert_not_called()
        self.sdk.place_order.assert_not_called()

    def test_http_417_claim_is_never_replayed_and_resolution_requires_exclusion(self):
        from midas_core.recovery_lock import exclusive_operation
        self.sdk.place_order.return_value = response({},417)
        with self.assertRaises(RuntimeError):
            self.submit()
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        with self.assertRaisesRegex(ValueError,"claimed"):
            self.submit()
        with exclusive_operation(self.path), self.assertRaisesRegex(RuntimeError, "busy"):
            self.broker.resolve_claim_not_placed("o1",actor="test",evidence="fixture")
        self.sdk.place_order.assert_called_once()

    def test_acknowledged_order_cannot_be_resolved_as_never_placed(self):
        self.submit()
        with self.assertRaisesRegex(ValueError,"acknowledged"):
            self.broker.resolve_claim_not_placed("o1",actor="test",evidence="fixture")

    def test_partial_cancellation_preserves_actual_quantity_and_never_replays(self):
        from unittest.mock import patch
        import sqlite3
        from contextlib import closing
        self.intent.update(quantity=2, limit_price="0.04")
        self.approve()
        self.submit()
        def detail(status,qty):
            return response({"orders":[{"client_order_id":self.cid,"status":status,
                         "quantity":"2","filled_quantity":qty,"filled_price":"0.03"}]})
        self.sdk.get_order_detail.return_value=detail("PARTIAL_FILLED","1")
        self.assertTrue(self.broker.reconcile_submissions()[0]["resolved"])
        self.sdk.get_order_detail.return_value=detail("CANCELLED","0")
        self.assertFalse(self.broker.reconcile_submissions()[0]["resolved"])
        self.sdk.get_order_detail.return_value=detail("CANCELLED","1")
        self.assertTrue(self.broker.reconcile_submissions()[0]["resolved"])
        restarted=WebullPaperOrders("paper-test",self.path)
        self.assertEqual(restarted.owned_quantity(self.intent["contract_id"]),1)
        self.assertEqual(restarted.reconcile_submissions(),[])
        self.sdk.place_order.assert_called_once()

    def test_terminal_fill_requires_quantity_price_and_account(self):
        self.submit()
        row = {"client_order_id": self.cid, "status": "FILLED", "filled_quantity": "1", "filled_price": "0.04"}
        for override in ({"filled_quantity": "0"}, {"filled_price": "NaN"}, {"account_id": "other"}, {"side":"SELL"}, {"contract_id":"other"}):
            self.sdk.get_order_detail.return_value = response({"orders": [{**row, **override}]})
            self.assertFalse(self.broker.reconcile_submissions()[0]["resolved"])
        self.sdk.get_order_detail.return_value = response({"orders": [row]})
        self.assertTrue(self.broker.reconcile_submissions()[0]["resolved"])
        self.assertEqual(WebullPaperOrders("paper-test", self.path, execution_authority=self.authority).reconcile_submissions(), [])
        self.sdk.place_order.assert_called_once()

    def test_sell_to_close_cannot_open_short(self):
        self.intent.update(side="sell_to_close", contract_id="SPY270115P00500000")
        self.approve()
        self.submit()
        payload = self.sdk.place_order.call_args.args[1][0]
        self.assertEqual((payload["side"], payload["position_intent"]), ("SELL", "SELL_TO_CLOSE"))
        self.assertEqual(payload["legs"][0]["option_type"], "PUT")

    def test_offline_intent_cannot_be_placed_even_with_matching_approvals(self):
        for origin in ("synthetic", "offline_replay", "unknown", "", None):
            if origin is None:
                self.intent.pop("execution_origin", None)
            else:
                self.intent["execution_origin"] = origin
            self.approve()
            with self.assertRaisesRegex(ValueError, "cannot reach"):
                self.submit()
        self.sdk.preview_order.assert_not_called()
        self.sdk.place_order.assert_not_called()

    def test_reject_crossed_or_modified_approvals_before_preview(self):
        for target, changes in [(self.order, {"paper_account_id": "other"}),
                                (self.order, {"quantity": 2}), (self.order, {"paper_only": False}),
                                (self.validation, {"valid": False}), (self.risk, {"approved": False}),
                                (self.risk, {"approved": "false"}), (self.validation, {"paper_only": False}),
                                (self.risk, {"input_ids": ["other", "o1"]}),
                                (self.validation, {"input_ids": ["o1", "other"]})]:
            with self.subTest(changes=changes), patch.dict(target, changes), self.assertRaises(ValueError):
                self.submit()
        self.sdk.preview_order.assert_not_called()
        self.sdk.place_order.assert_not_called()

    def test_delayed_quote_blocks_both_sides_and_leaves_intent_unclaimed(self):
        for side in ("sell_to_close", "buy_to_open"):
            self.intent["side"] = side
            self.approve()
            with patch("webull_paper_orders.read_option_quote", return_value={"delay_minutes":15}) as read:
                with self.assertRaisesRegex(ValueError, "delayed"):
                    self.submit()
                self.assertEqual(read.call_args.args[1], self.intent["contract_id"])
        self.sdk.place_order.assert_not_called()
        self.submit()

    def test_bad_preview_never_places(self):
        for preview in [response({}, 403), response({}),
                        response({"currency": "CAD", "estimated_cost": "5", "estimated_transaction_fee": "0"}),
                        response({"estimated_cost": "NaN", "estimated_transaction_fee": "0"}),
                        response({"estimated_cost": "10.01", "estimated_transaction_fee": "0"}),
                        response({"estimated_cost": "5", "estimated_transaction_fee": "0.26"})]:
            self.sdk.preview_order.return_value = preview
            with self.assertRaises((ValueError, RuntimeError)):
                self.submit()
        self.sdk.place_order.assert_not_called()

    def test_ambiguous_placement_stays_claimed_and_terminal_order_is_not_cancelled(self):
        self.sdk.place_order.side_effect = TimeoutError("sensitive SDK error")
        with self.assertRaisesRegex(RuntimeError, "^Webull PaperTrade placement failed \\(no usable response\\)$"):
            self.submit()
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        with self.assertRaisesRegex(ValueError, "claimed"):
            self.submit()
        self.sdk.place_order.assert_called_once()
        self.sdk.get_order_detail.return_value = self.detail("FILLED")
        self.assertEqual(self.broker.cancel("o1")["status"], "FILLED")
        self.sdk.cancel_order.assert_not_called()

    def test_cancel_requires_matching_account_and_order_detail(self):
        self.submit()
        other = WebullPaperOrders("other", self.path)
        with self.assertRaisesRegex(ValueError, "Unknown"):
            other.cancel("o1")
        self.sdk.get_order_detail.assert_not_called()
        self.sdk.get_order_detail.return_value = response({"orders": [{"client_order_id": "other", "status": "PENDING"}]})
        with self.assertRaises(RuntimeError):
            self.broker.cancel("o1")
        self.sdk.cancel_order.assert_not_called()

    def test_reconcile_submissions_is_read_only_and_reports_unknown(self):
        self.submit()
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        self.sdk.get_order_detail.return_value = self.detail("SUBMITTED")
        result = self.broker.reconcile_submissions()
        self.assertEqual(result[0]["order_id"], "o1")
        self.assertTrue(result[0]["resolved"])
        self.assertEqual(result[0]["detail"]["status"], "SUBMITTED")
        self.sdk.get_order_detail.side_effect = TimeoutError()
        self.assertFalse(self.broker.reconcile_submissions()[0]["resolved"])
        self.sdk.place_order.assert_called_once()
        self.sdk.cancel_order.assert_not_called()

    def test_zero_fill_cancellation_cached_across_restart(self):
        self.submit()
        self.sdk.get_order_detail.return_value = self.detail("CANCELLED")
        self.assertTrue(self.broker.reconcile_submissions()[0]["resolved"])
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        self.assertEqual(self.broker.reconcile_submissions(), [])
        self.sdk.get_order_detail.assert_called_once()
        with self.assertRaises(ValueError):
            self.broker.resolve_claim_not_placed("o1", actor="operator", evidence="contradiction")

    def test_confirmed_not_placed_preserves_duplicate_protection(self):
        self.sdk.place_order.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            self.submit()
        self.sdk.get_order_detail.return_value = response({"orders": []})
        self.assertFalse(self.broker.reconcile_submissions()[0]["resolved"])
        self.broker.resolve_claim_not_placed("o1", actor="operator", evidence="synthetic authoritative confirmation")
        self.broker = WebullPaperOrders("paper-test", self.path, execution_authority=self.authority)
        self.assertEqual(self.broker.reconcile_submissions(), [])
        with self.assertRaisesRegex(ValueError, "claimed"):
            self.submit()
        self.sdk.place_order.assert_called_once()

    def history(self):
        return self.broker.historical_order("o1", start_time="2026-11-18T05:00:00.000Z",
                                            end_time="2026-11-19T04:59:59.999Z")

    def test_history_follows_cursor_without_releasing_claim(self):
        self.sdk.place_order.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            self.submit()
        self.sdk.list_order_history.side_effect = [
            response({"data": [{"orders": [{"client_order_id": "unrelated", "status": "FILLED"}]}],
                      "pagination_key": "next"}),
            response({"data": [{"orders": [{"client_order_id": self.cid, "status": "CANCELLED",
                                           "filled_quantity": "0"}]}]})]
        result = self.history()
        self.assertTrue(result["found"])
        self.assertFalse(result["authorizes_release"])
        self.assertEqual(result["detail"]["status"], "CANCELLED")
        self.sdk.list_order_history.assert_called_with("paper-test", start_time="2026-11-18T05:00:00.000Z",
                                                     end_time="2026-11-19T04:59:59.999Z", pagination_key="next")
        self.sdk.get_order_detail.return_value = response({}, 417)
        self.assertFalse(self.broker.reconcile_submissions()[0]["resolved"])
        self.sdk.place_order.assert_called_once()
        self.sdk.cancel_order.assert_not_called()

    def test_history_absence_is_distinct_from_failure(self):
        self.submit()
        self.sdk.list_order_history.return_value = response({"data": []})
        self.assertEqual(self.history(), {"found": False, "detail": None, "authorizes_release": False})
        for bad in (response({}, 417), response([]), response({"data": [], "has_next": True}),
                    response({"data": [], "account_id": "wrong"}),
                    response({"data": [], "pagination_key": "repeat"}),
                    response({"data": [{"orders": [{"client_order_id": self.cid, "account_id": "wrong"}]}]})):
            self.sdk.list_order_history.return_value = bad
            with self.assertRaises(RuntimeError):
                self.history()
        self.sdk.place_order.assert_called_once()

    def test_history_rejects_invalid_window_and_unknown_claim(self):
        with self.assertRaises(ValueError):
            self.history()
        with self.assertRaises(ValueError):
            self.broker.historical_order("o1", start_time="2026-11-18", end_time="2026-11-19")
        self.sdk.list_order_history.assert_not_called()

    def test_history_incompatible_sdk_fails_before_request(self):
        self.submit()
        def legacy(account_id, start_date=None, end_date=None, page_size=10):
            self.fail("Incompatible SDK must not be invoked")
        self.sdk.list_order_history = legacy
        with self.assertRaisesRegex(RuntimeError, "Installed Webull SDK"):
            self.history()
        self.sdk.place_order.assert_called_once()
        self.sdk.cancel_order.assert_not_called()

    def test_history_missing_current_method_does_not_fall_back(self):
        self.submit()
        del self.sdk.list_order_history
        with self.assertRaisesRegex(RuntimeError, "Installed Webull SDK"):
            self.history()
        self.sdk.get_order_history.assert_not_called()
        self.sdk.place_order.assert_called_once()
        self.sdk.cancel_order.assert_not_called()
