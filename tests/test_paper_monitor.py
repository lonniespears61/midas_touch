import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from midas_core import paper_monitor


class PaperMonitorTests(unittest.TestCase):
    def test_joe_reads_same_account_snapshot_and_preserves_partial_evidence(self):
        account_id = "private-cash-1234"
        contract = "SPY261203C00765000"
        row = {"currency": "USD", "symbol": "SPY", "legs": [{"symbol": contract}],
               "quantity": "2", "cost_price": "1.12", "instrument_type": "OPTION",
               "option_strategy": "SINGLE"}
        client = Mock()
        def response(payload):
            return Mock(status_code=200, json=Mock(return_value=payload))
        client.account_v2.get_account_list.return_value = response([
            {"account_id": "margin", "account_class": "INDIVIDUAL_MARGIN"},
            {"account_id": account_id, "account_class": "INDIVIDUAL_CASH"}])
        client.account_v2.get_account_position.return_value = response([
            {**row, "legs": [{"symbol": "SPY"}]},
            {**row, "symbol": "QQQ", "cost_price": "NaN"}, row])
        client.account_v2.get_account_balance.return_value = response({"account_id": account_id})
        client.order_v3.list_order_open.return_value = response({"data": []})
        quote = {"symbol": contract, "quote_time": 1000, "delay_minutes": 15,
                 "bid": "1.12", "ask": "1.20"}
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(paper_monitor, "create_trade_client", return_value=client),
              patch.object(paper_monitor, "market_snapshot", return_value={}),
              patch("midas_core.webull_position_observation.read_option_quote", return_value=quote) as reader):
            report = paper_monitor.poll(Path(tmp) / "monitor.db")
        client.account_v2.get_account_position.assert_called_once_with(account_id)
        reader.assert_called_once_with(client, contract)
        self.assertEqual(report["position_count"], 3)
        first, second, third = report["position_observations"]
        self.assertIsNone(first["contract_id"])
        self.assertIsNone(second["contract_id"])
        self.assertIsNone(second["broker_cost_price_usd"])
        self.assertEqual(third["broker_cost_price_usd"], "1.12")
        self.assertEqual(third["reported_quantity"], "2")
        self.assertEqual(third["quote_status"], "delayed")
        self.assertEqual(third["missing_evidence"], ["available_quantity", "acquisition_total", "closing_cost"])
        for observation in (first, second, third):
            self.assertFalse(observation["order_authorized"])
            self.assertEqual(observation["status"], "unavailable")
            self.assertNotIn("estimated_net_profit", observation)
        self.assertNotIn(account_id, json.dumps(report))
        client.order_v3.place_order.assert_not_called()

    def test_quote_failure_preserves_account_observation_without_sdk_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "checks.sqlite3"
            with (patch.object(paper_monitor, "create_trade_client"),
                  patch.object(paper_monitor, "select_paper_account", return_value={"account_id": "account-secret"}),
                  patch.object(paper_monitor, "read_position_rows", return_value=[{"symbol": "SPY"}]),
                  patch.object(paper_monitor, "account_checks",
                               return_value={"account": "...cret", "open_order_count": 2}),
                  patch.object(paper_monitor, "market_snapshot", side_effect=RuntimeError("private"))):
                result = paper_monitor.poll(db)
            with closing(sqlite3.connect(db)) as conn:
                stored, = conn.execute("SELECT report FROM paper_checks").fetchone()
        self.assertEqual(json.loads(stored), result)
        self.assertNotIn("private", stored)
        self.assertNotIn("account-secret", stored)
        self.assertEqual((result["position_count"], result["open_order_count"]), (1, 2))
        observation, = result["position_observations"]
        self.assertEqual(observation["quote_status"], "unverified contract")
        self.assertEqual(result["failed_read"], "market data")
