import unittest
from copy import deepcopy
from midas_core.ben_learning import learn

class LearningTests(unittest.TestCase):
    def session(self, day, suffix):
        start=day+"T15:00:00Z"
        end=day+"T15:15:00Z"
        return dict(day=day, prediction_grades=[dict(provenance="synthetic",
            predicted_at=start,due_at=end,prediction_id="p",rules_version="v",
            diagnostic="SPY_midpoint_15m",direction_outcome="unsuccessful",
            quote_ids=["a"+suffix,"b"+suffix])],
            decision_review=dict(provenance="synthetic",decisions=[dict(
                decision_id="d"+suffix,timestamp=start,rules_version="v",
                action="do_nothing",reason="no signal",status="abstained",
                hypothetical=dict(status="evaluated",net="2.50"))]),
            trade_review=dict(provenance="synthetic",status="final",session=day,
                trades=[dict(trade_id="t"+suffix,entry_at=start,exit_at=end,
                             net_before_operating_costs="-1.50",outcome="loss")]))
    def run_learning(self, rows):
        return learn(rows,provenance="synthetic",as_of="2026-12-15T22:00:00Z")
    def setUp(self):
        self.a=self.session("2026-12-14","1")
        self.b=self.session("2026-12-15","2")
    def test_recurring_patterns_and_separation(self):
        result=self.run_learning([self.a,self.b])
        by_kind={p["kind"]:p for p in result["patterns"]}
        self.assertEqual(by_kind["prediction_diagnostic"]["count"],2)
        self.assertEqual(by_kind["hypothetical"]["sum_net_before_overhead"],"5.00")
        self.assertEqual(by_kind["trade_episode"]["sum_net_before_overhead"],"-3.00")
        self.assertFalse(result["rule_changes_applied"])
    def test_one_day_not_recurring(self):
        self.assertEqual(self.run_learning([self.a])["patterns"],[])
    def test_duplicate_session_or_trade(self):
        with self.assertRaises(ValueError):
            self.run_learning([self.a,self.a])
        self.b["trade_review"]["trades"][0]["trade_id"]="t1"
        with self.assertRaises(ValueError):
            self.run_learning([self.a,self.b])
    def test_unverified_not_zero(self):
        self.a["trade_review"]["status"]="provisional"
        self.a["prediction_grades"][0]["direction_outcome"]="pending"
        self.a["decision_review"]["decisions"][0]["hypothetical"]={"status":"unknown","net":None}
        r=self.run_learning([self.a])
        self.assertEqual(r["coverage"]["trade_sessions_unverified"],1)
        self.assertEqual(r["coverage"]["predictions_unscored"],1)
        self.assertEqual(r["coverage"]["hypothetical_unknown"],1)
    def test_mixed_provenance(self):
        self.a["trade_review"]["provenance"]="Webull PaperTrade"
        with self.assertRaises(ValueError):
            self.run_learning([self.a])
    def test_future_and_mismatched_outcome(self):
        self.a["prediction_grades"][0]["due_at"]="2026-12-16T15:00:00Z"
        with self.assertRaises(ValueError):
            self.run_learning([self.a])
        self.a=self.session("2026-12-14","1")
        self.a["trade_review"]["trades"][0]["outcome"]="win"
        with self.assertRaises(ValueError):
            self.run_learning([self.a])
    def test_deterministic_order(self):
        self.assertEqual(self.run_learning([self.a,self.b]),self.run_learning([self.b,self.a]))

if __name__=="__main__":
    unittest.main()
