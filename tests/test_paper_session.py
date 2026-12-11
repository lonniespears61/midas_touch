import json
import unittest
from pathlib import Path

from midas_core.paper_session import replay


class PaperSessionTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("fixtures").joinpath("paper_sessions.json").read_text())
        self.first = self.data["sessions"][0]

    def test_end_to_end_and_idle_day_cost(self):
        report = replay(self.data)
        traded, idle = report["sessions"]
        self.assertEqual([order["execution"]["fill_price"] for order in traded["orders"]], [0.05, 0.20])
        self.assertEqual(traded["direction_grade"]["direction_outcome"], "successful")
        self.assertEqual(traded["financials"]["true_net_profit"], 11.70)
        self.assertEqual(idle["financials"]["true_net_profit"], -1)
        self.assertEqual(report["mean_daily_net"], 5.35)
        self.assertEqual(report["max_daily_drawdown"], 1)
        self.assertFalse(report["mean_meets_10"])
        self.assertEqual(report, replay(self.data))

    def test_missing_exit_is_open_and_unscorable(self):
        for field, value in [("bid_size", 0), ("contract_id", "another contract"),
                             ("delay_minutes", 15), ("timestamp", "2026-06-01T10:14:50-04:00"),
                             ("available_at", "2026-06-01T10:15:02-04:00"), ("bid", 50)]:
            with self.subTest(field=field):
                quote = self.first["quotes"][1]
                original = quote[field]
                quote[field] = value
                report = replay(self.data)
                self.assertEqual(report["unresolved_exits"], 1)
                self.assertIsNone(report["mean_meets_10"])
                self.assertIsNone(report["sessions"][0]["financials"]["target_met"])
                quote[field] = original

    def test_unavailable_inputs_cannot_drive_entry(self):
        for source, field in [(self.first["stories"][0], "observed_at"),
                              (self.first["bars"][4], "available_at"),
                              (self.first["quotes"][0], "available_at")]:
            original = source[field]
            source[field] = "2026-06-01T10:01:00-04:00"
            self.assertEqual(replay(self.data)["sessions"][0]["status"], "no_trade")
            source[field] = original
        self.first["bars"].pop(2)
        self.assertEqual(replay(self.data)["sessions"][0]["status"], "no_trade")

    def test_risk_rejection_and_unreconciled_bills(self):
        self.data["equity"] = 100
        self.data["monthly_bills"].pop()
        report = replay(self.data)
        self.assertEqual(report["sessions"][0]["status"], "entry_rejected")
        self.assertIsNone(report["mean_daily_net"])

    def test_down_prediction_uses_put_despite_losing_option(self):
        self.first["stories"][0]["title"] = "Federal Reserve rate hike"
        for i, bar in enumerate(self.first["bars"]):
            for key in ("open", "high", "low", "close"):
                bar[key] = 604 - i
        for quote in self.first["quotes"]:
            quote["contract_id"] = quote["contract_id"].replace("C", "P")
        self.first["quotes"][1]["bid"] = 0.01
        row = replay(self.data)["sessions"][0]
        self.assertEqual(row["direction_grade"]["direction_outcome"], "successful")
        self.assertEqual(row["financials"]["true_net_profit"], -7.30)

    def test_over_budget_premium_is_rejected_before_entry(self):
        self.first["quotes"][0].update(bid=1, ask=1.1)
        row = replay(self.data)["sessions"][0]
        self.assertEqual(row["status"], "entry_rejected")
        self.assertEqual(row["orders"][0]["risk"]["reason"], "projected_daily_loss_limit_exceeded")
        self.assertIsNone(row["orders"][0].get("execution"))

    def test_registered_sessions_required(self):
        self.data["sessions"].pop()
        with self.assertRaises(ValueError):
            replay(self.data)

    def test_joe_checks_position_without_using_future_exit_quotes(self):
        quote = {**self.first["quotes"][0], "timestamp": "2026-06-01T10:05:00-04:00",
                 "available_at": "2026-06-01T10:05:01-04:00"}
        self.first["quotes"].append(quote)
        row = replay(self.data)["sessions"][0]
        checks = row["position_checks"]
        self.assertEqual([c["fresh_bid"] for c in checks], [0.04, None])
        self.assertEqual([d["action"] for d in row["decisions"]], ["enter", "hold", "hold", "exit"])
        self.assertTrue(all(c["opening_fill_id"] == row["orders"][0]["execution"]["id"] for c in checks))
        self.assertEqual(row["financials"]["true_net_profit"], 11.70)
