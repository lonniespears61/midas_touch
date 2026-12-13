import unittest
from midas_core.ben_forward_grading import grade

class BenForwardGradingTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(prediction_id="p", rules_version="v", predicted_at="2026-12-14T14:30:00Z",
                      decision="prediction", direction="up", symbols=["SPY"], horizon="minutes-to-hours")
        self.a = self.quote("a", "2026-12-14T14:30:00Z", "600", "602")
        self.b = self.quote("b", "2026-12-14T14:45:00Z", "602", "604")

    def quote(self, id, stamp, bid, ask):
        return dict(id=id, symbol="SPY", provenance="paper_sandbox", delay_minutes=0,
                    freshness_verified=True, observed_at=stamp, received_at=stamp, bid=bid, ask=ask)

    def run_grade(self, **kwargs):
        return grade(self.p, self.a, self.b, as_of=kwargs.get("as_of", "2026-12-14T14:46:00Z"),
                     provenance="paper_sandbox")

    def test_correct_and_wrong(self):
        result = self.run_grade()
        self.assertEqual(result["direction_outcome"], "successful")
        self.assertEqual(result["quote_ids"], ["a", "b"])
        self.assertEqual(result["diagnostic"], "SPY_midpoint_15m")
        self.p["direction"] = "down"
        self.assertEqual(self.run_grade()["direction_outcome"], "unsuccessful")

    def test_incomplete(self):
        self.assertEqual(self.run_grade(as_of="2026-12-14T14:44:59Z")["pending_reason"], "horizon incomplete")

    def test_bad_quotes(self):
        for changes in ({"delay_minutes":15}, {"freshness_verified":False}, {"provenance":"synthetic"},
                        {"observed_at":"2026-12-14T14:43:00Z"}, {"received_at":"2026-12-14T14:45:01Z"},
                        {"bid":"NaN"}, {"ask":"1"}, {"id":"a"}):
            with self.subTest(changes=changes):
                old = self.b
                self.b = dict(old, **changes)
                self.assertEqual(self.run_grade()["direction_outcome"], "pending")
                self.b = old

    def test_no_prediction_and_other_symbol(self):
        self.p["symbols"] = ["AAPL"]
        self.assertEqual(self.run_grade()["direction_outcome"], "not applicable")
        self.p["decision"] = "no prediction"
        self.assertEqual(self.run_grade()["direction_outcome"], "no prediction")

    def test_missing_quote(self):
        self.b = None
        self.assertEqual(self.run_grade()["direction_outcome"], "pending")

if __name__ == "__main__":
    unittest.main()
