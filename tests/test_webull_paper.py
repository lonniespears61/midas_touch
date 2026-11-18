import unittest

from midas_core.webull_paper import run_connection_check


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
    def get_order_open(self, account_id):
        return Response({"data": []})


class TradeClient:
    def __init__(self, accounts):
        self.account_v2 = AccountApi(accounts)
        self.order_v3 = OrderApi()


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


if __name__ == "__main__":
    unittest.main()
