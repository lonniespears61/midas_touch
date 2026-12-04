import unittest
from midas_core.historical_comparison import paired_net

def report(values):
    return {"sessions": [{"session": f"2026-08-{i+1:02d}", "status": "no_trade",
                          "financials": {"target_status": "final", "true_net_profit": v}}
                         for i, v in enumerate(values)]}

class ComparisonTests(unittest.TestCase):
    def test_matched_daily_difference(self):
        result = paired_net(report([12, -1]), report([2, -1]))
        self.assertEqual(result["mean_daily_difference"], 5)
        self.assertAlmostEqual(result["standard_error"], 5)
    def test_missing_or_unresolved(self):
        for value in (None, float("nan")):
            self.assertFalse(paired_net(report([12, value]), report([2, -1]))["complete"])
        a = report([12, -1])
        a["sessions"][0]["status"] = "unresolved_exit"
        self.assertFalse(paired_net(a, report([2, -1]))["complete"])
    def test_dates_must_match(self):
        with self.assertRaises(ValueError):
            paired_net(report([12]), report([2, -1]))


    def test_three_candidates(self):
        import json
        from pathlib import Path
        from midas_core.historical_comparison import compare
        packet = json.loads(Path(__file__).with_name("fixtures").joinpath("paper_sessions.json").read_text())
        with self.assertRaises(ValueError):
            compare(packet)
        packet["comparison_evidence_verified"] = True
        result = compare(packet)
        self.assertEqual(set(result["reports"]), {"combined", "jones", "carnac"})
        self.assertEqual(result["combined_minus_jones"]["mean_daily_difference"], 0)
        packet["sessions"][0]["stories"] = []
        result = compare(packet)
        self.assertEqual(result["reports"]["jones"]["closed_trades"], 1)
        self.assertEqual(result["reports"]["combined"]["closed_trades"], 0)
        self.assertEqual(result["reports"]["carnac"]["closed_trades"], 0)


    def test_jones_lineage_and_offline_origin(self):
        import json
        from pathlib import Path
        from midas_core.historical_comparison import compare
        packet = json.loads(Path(__file__).with_name("fixtures").joinpath("paper_sessions.json").read_text())
        packet["comparison_evidence_verified"] = True
        row = compare(packet)["reports"]["jones"]["sessions"][0]
        self.assertIsNone(row["trade"]["prediction_id"])
        self.assertEqual(row["decisions"][0]["input_ids"], row["trade"]["jones_observation_ids"])
        self.assertEqual(row["candidate_direction_grade"], "successful")
        for attempt in row["orders"]:
            self.assertEqual(attempt["order"]["execution_origin"], "offline_replay")
