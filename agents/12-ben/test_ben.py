import unittest

from ben import audit, render


def payload():
    return {
        "mode": "paper",
        "period": "2026-11",
        "actual_trading_days_in_month": 21,
        "trading_days_covered": 21,
        "monthly_operating_cost": 20.59,
        "daily_true_net_target": 10,
        "predictions": [
            {"id": f"p-{i}", "outcome": "successful" if i <= 5 else "unsuccessful"}
            for i in range(1, 11)
        ],
        "trades": [
            {"id": "t-1", "mode": "paper", "status": "closed", "gross_pnl": 31, "fees": 1},
            {"id": "t-2", "mode": "paper", "status": "closed", "gross_pnl": -19, "fees": 1},
            {"id": "t-3", "mode": "paper", "status": "closed", "gross_pnl": 41, "fees": 1},
            {"id": "t-4", "mode": "paper", "status": "closed", "gross_pnl": -9, "fees": 1},
            {"id": "t-5", "mode": "paper", "status": "open"},
        ],
        "suggested_rules": [
            {"rule": "Example proposal only", "evidence": "Two fixture losses shared a test attribute."}
        ],
    }


class BenTests(unittest.TestCase):
    def test_prediction_summary(self):
        report = audit(payload())
        self.assertEqual(report["prediction_summary"]["total"], 10)
        self.assertEqual(report["prediction_summary"]["successful"], 5)
        self.assertEqual(report["prediction_summary"]["success_rate"], 0.5)

    def test_trade_statistics_and_expectancy(self):
        report = audit(payload())
        summary = report["trade_summary"]
        self.assertEqual(summary["closed"], 4)
        self.assertEqual(summary["open"], 1)
        self.assertEqual(summary["win_rate"], 0.5)
        self.assertEqual(summary["average_win"], 35.0)
        self.assertEqual(summary["average_loss"], 15.0)
        self.assertEqual(summary["payoff_ratio"], 2.3333)
        self.assertEqual(summary["expectancy_per_closed_trade"], 10.0)

    def test_monthly_cost_is_deducted_once(self):
        financial = audit(payload())["financial_summary"]
        self.assertEqual(financial["gross_realized_pnl"], 44.0)
        self.assertEqual(financial["trade_level_fees"], 4.0)
        self.assertEqual(financial["trading_profit"], 40.0)
        self.assertEqual(financial["allocated_operating_cost"], 20.59)
        self.assertEqual(financial["true_net_profit"], 19.41)
        self.assertEqual(financial["true_net_target"], 210.0)

    def test_partial_period_allocates_by_actual_trading_days(self):
        data = payload()
        data["trading_days_covered"] = 1
        financial = audit(data)["financial_summary"]
        self.assertEqual(financial["allocated_operating_cost"], 0.98)
        self.assertEqual(financial["true_net_target"], 10.0)

    def test_paper_and_live_cannot_mix(self):
        data = payload()
        data["trades"][0]["mode"] = "live"
        with self.assertRaises(ValueError):
            audit(data)

    def test_open_trade_does_not_enter_realized_results(self):
        data = payload()
        data["trades"] = [{"id": "open", "status": "open", "mode": "paper"}]
        report = audit(data)
        self.assertEqual(report["trade_summary"]["closed"], 0)
        self.assertIsNone(report["trade_summary"]["win_rate"])
        self.assertEqual(report["financial_summary"]["trading_profit"], 0.0)

    def test_suggested_rule_requires_approval(self):
        report = audit(payload())
        self.assertEqual(report["suggested_rules"][0]["status"], "awaiting explicit approval")
        self.assertIn("Example proposal only", render(report))

    def test_invalid_days_rejected(self):
        data = payload()
        data["trading_days_covered"] = 22
        with self.assertRaises(ValueError):
            audit(data)


if __name__ == "__main__":
    unittest.main()
