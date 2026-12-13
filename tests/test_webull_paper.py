import unittest
import hashlib
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from importlib.util import find_spec
from unittest.mock import Mock, patch

from midas_core.webull_paper import create_trade_client, paper_request, run_connection_check
from midas_core.paper_account_probe import inspect_account


class Response:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class AccountApi:
    def __init__(self, accounts):
        self.accounts = accounts

    def get_account_list(self):
        return Response(self.accounts)

    def get_account_balance(self, account_id):
        return Response({"account_id": account_id, "buying_power": "1000"})

    def get_account_position(self, account_id):
        return Response({"data": [{"symbol": "SPY"}]})


class OrderApi:
    def list_order_open(self, account_id, pagination_key=None):
        return Response({"data": []})


class TradeClient:
    def __init__(self, accounts):
        self.account_v2 = AccountApi(accounts)
        self.order_v3 = OrderApi()


class JournalAccountTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "claims.db"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE webull_paper_submissions(account_key TEXT)")
            db.execute("INSERT INTO webull_paper_submissions VALUES (?)",
                       (hashlib.sha256(b"private-test-id").hexdigest(),))

    def test_journal_match_does_not_disclose_identity_or_change_source(self):
        before = self.path.read_bytes()
        client = TradeClient([{"account_id":"other"}, {"account_id":"private-test-id"}])
        client.account_v2.get_account_balance = Mock(return_value=Response(
            dict(total_asset_currency="USD", total_net_liquidation_value="12345.67")))
        report = inspect_account(client, self.path)
        client.account_v2.get_account_balance.assert_called_once_with("private-test-id")
        self.assertEqual(report["position_count"], 1)
        self.assertFalse(report["order_authorized"])
        self.assertNotIn("private-test-id", str(report))
        self.assertNotIn("12345.67", str(report))
        self.assertEqual(self.path.read_bytes(), before)

    def test_ambiguous_and_wrong_identity_block_reads(self):
        for ids in [["other"], ["private-test-id"] * 2]:
            client = TradeClient([dict(account_id=k) for k in ids])
            client.account_v2.get_account_balance = Mock()
            with self.assertRaises(ValueError):
                inspect_account(client, self.path)
            client.account_v2.get_account_balance.assert_not_called()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO webull_paper_submissions VALUES ('other')")
        with self.assertRaises(ValueError):
            inspect_account(TradeClient([dict(account_id="private-test-id")]), self.path)

    def test_incomplete_positions_cannot_look_flat(self):
        client = TradeClient([dict(account_id="one")])
        client.account_v2.get_account_position = Mock(return_value=Response(dict(data=[],has_next=True)))
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            run_connection_check(client)


class WebullPaperConnectionTests(unittest.TestCase):
    def test_read_only_connection_check(self):
        report = run_connection_check(
            TradeClient([{"account_id": "ACCOUNT1234", "account_type": "CASH"}])
        )
        self.assertTrue(report["connected"])
        self.assertEqual(report["account"], "...1234")
        self.assertEqual(report["position_count"], 1)
        self.assertEqual(report["open_order_count"], 0)
        self.assertFalse(report["trading_attempted"])

    def test_multiple_accounts_require_explicit_selection(self):
        client = TradeClient([
            {"account_id": "A1", "account_type": "CASH"},
            {"account_id": "A2", "account_type": "MARGIN"},
        ])
        with self.assertRaisesRegex(RuntimeError, "WEBULL_ACCOUNT_ID"):
            run_connection_check(client)

    def test_explicit_account_selection(self):
        client = TradeClient([
            {"account_id": "A1", "account_type": "CASH"},
            {"account_id": "A2", "account_type": "MARGIN"},
        ])
        report = run_connection_check(client, requested_account_id="A2")
        self.assertEqual(report["account_type"], "MARGIN")

    def test_unique_account_class_and_open_order_pagination(self):
        client = TradeClient([{"account_id": "c", "account_class": "INDIVIDUAL_CASH"},
                              {"account_id": "m", "account_class": "INDIVIDUAL_MARGIN"}])
        client.order_v3.list_order_open = Mock(side_effect=[
            Response({"data": [{"orders": [{}, {}]}], "pagination_key": "next"}),
            Response({"data": [{"orders": [{}]}]})])
        report = run_connection_check(client, account_class="INDIVIDUAL_CASH")
        self.assertEqual(report["open_order_count"], 3)
        client.order_v3.list_order_open.assert_called_with("c", pagination_key="next")
        with self.assertRaisesRegex(RuntimeError, "exactly one"):
            run_connection_check(client, account_class="FUTURES")

    def test_sdk_error_omits_signed_request_details(self):
        error = RuntimeError("private request contents")
        error.http_status = 417
        error.error_code = "OPENAPI_PARAM_ERR"
        with self.assertRaisesRegex(RuntimeError, r"^Webull PaperTrade status failed \(HTTP 417, OPENAPI_PARAM_ERR\)$"):
            paper_request("status", Mock(side_effect=error))

    @unittest.skipUnless(find_spec("webull"), "requires official SDK")
    def test_sdk_initialization_and_orders_target_sandbox(self):
        import json
        from urllib.parse import urlsplit
        from requests import Response as HttpResponse

        urls = []
        def send(request, **kwargs):
            url = urlsplit(request.url)
            urls.append((url.scheme, url.netloc, url.path))
            self.assertIs(kwargs["verify"], True)
            self.assertIs(kwargs["allow_redirects"], False)
            response = HttpResponse()
            response.status_code = 200
            response._content = json.dumps({"token_check_enabled": False}).encode()
            return response

        with patch("webull.core.http.response.Session.send", side_effect=send):
            orders = create_trade_client("test-key", "test-secret").order_v3
            payload = [{"client_order_id": "o1", "market": "US", "instrument_type": "OPTION"}]
            orders.preview_order("test-account", payload)
            orders.place_order("test-account", payload)
            orders.get_order_detail("test-account", "o1")
            orders.cancel_order("test-account", "o1")
        self.assertEqual(urls, [("https", "api.sandbox.webull.com", path) for path in
                                ("/openapi/config", "/trading/orders/preview", "/trading/orders/place",
                                 "/trading/orders/get", "/trading/orders/cancel")])

    @unittest.skipUnless(find_spec("webull"), "requires official SDK")
    def test_sdk_history_current_wire_contract(self):
        import json
        import inspect
        from urllib.parse import urlsplit, parse_qs
        from requests import Response as HttpResponse

        calls = []
        def send(request, **kwargs):
            url = urlsplit(request.url)
            self.assertEqual((url.scheme, url.netloc), ("https", "api.sandbox.webull.com"))
            self.assertIs(kwargs["verify"], True)
            self.assertIs(kwargs["allow_redirects"], False)
            calls.append((request.method, url.path, parse_qs(url.query), request.headers.get("x-version")))
            response = HttpResponse()
            response.status_code = 200
            response._content = json.dumps({"token_check_enabled": False, "data": [],
                                            "pagination_key": "next"}).encode()
            return response

        start = "2026-11-18T05:00:00.000Z"
        end = "2026-11-19T04:59:59.999Z"
        with patch("webull.core.http.response.Session.send", side_effect=send):
            orders = create_trade_client("test-key", "test-secret").order_v3
            method = orders.list_order_history
            inspect.signature(method).bind("test-account", start_time=start,
                                           end_time=end, pagination_key="next")
            method("test-account", start_time=start, end_time=end, pagination_key="next")
        self.assertEqual(len(calls), 2)
        verb, path, query, version = calls[-1]
        self.assertEqual(version, "v3")
        self.assertEqual((verb, path), ("GET", "/trading/orders/historical-orders/list"))
        for key, value in {"account_id": "test-account", "start_time": start,
                           "end_time": end, "pagination_key": "next"}.items():
            self.assertEqual(query.get(key), [value])
        self.assertFalse({"start_date", "end_date", "last_client_order_id", "page_size"} & query.keys())


if __name__ == "__main__":
    unittest.main()
