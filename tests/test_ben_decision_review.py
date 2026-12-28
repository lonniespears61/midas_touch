import unittest
from midas_core.ben_decision_review import review

class DecisionReviewTests(unittest.TestCase):
    def setUp(self):
        self.at="2026-12-14T15:00:00Z"
        self.due="2026-12-14T15:15:00Z"
        self.d=dict(id="d", timestamp=self.at, action="do_nothing", reason="no entry",
                    rules_version="v1", paper_only=True, input_ids=["p","j"])
        def quote(id, at, bid, ask):
            return dict(id=id, observed_at=at, received_at=at, contract="option",
                        provenance="synthetic", delay_minutes=0, freshness_verified=True,
                        bid=bid, ask=ask)
        self.alt=dict(decision_id="d", provenance="synthetic", registered_at=self.at,
                      exit_due_at=self.due, contract="option", quantity=1,
                      coverage_verified=True, feasible_at_decision=True, cost_model_frozen=True,
                      estimated_total_costs=".50",
                      entry_quote=quote("a",self.at,".04",".05"),
                      exit_quote=quote("b",self.due,".08",".09"))
    def run_review(self, **kwargs):
        return review([self.d], provenance="synthetic",
                      as_of=kwargs.pop("as_of","2026-12-14T15:16:00Z"), **kwargs)
    def test_abstention_without_evidence(self):
        r=self.run_review()["decisions"][0]
        self.assertEqual(r["status"],"abstained")
        self.assertEqual(r["opportunity"],"unknown")
    def test_missed_opportunity(self):
        r=self.run_review(alternatives=[self.alt])["decisions"][0]
        self.assertEqual(r["hypothetical"]["net"],"2.50")
        self.assertEqual(r["opportunity"],"hypothetical_missed_opportunity")
    def test_nonpositive_alternative(self):
        self.alt["exit_quote"].update(bid=".03",ask=".04")
        self.assertEqual(self.run_review(alternatives=[self.alt])["decisions"][0]["opportunity"],
                         "no_positive_frozen_alternative")
    def test_rejected_not_policy_failure(self):
        self.d["action"]="enter"
        rejection=dict(decision_id="d",stage="Warren",reason="daily loss",evidence_id="risk",timestamp=self.at)
        r=self.run_review(alternatives=[self.alt],rejections=[rejection])
        self.assertEqual(r["decisions"][0]["opportunity"],"hypothetical_positive_rejected")
        self.assertFalse(r["rule_changes_applied"])
    def test_pending_and_stale(self):
        r=self.run_review(alternatives=[self.alt],as_of=self.at)["decisions"][0]
        self.assertEqual(r["hypothetical"]["status"],"pending")
        self.alt["exit_quote"]["delay_minutes"]=15
        self.assertEqual(self.run_review(alternatives=[self.alt])["decisions"][0]["opportunity"],"unknown")
    def test_future_registration(self):
        self.alt["registered_at"]=self.due
        with self.assertRaises(ValueError):
            self.run_review(alternatives=[self.alt])
    def test_executed_trade(self):
        self.d["action"]="enter"
        t=dict(trade_id="t",decision_ids=["d"],outcome="win",exit_at=self.due)
        r=self.run_review(trade_review=dict(status="final",provenance="synthetic",trades=[t]))
        self.assertEqual(r["decisions"][0]["trade_ids"],["t"])
        self.assertEqual(r["counts"],{"executed":1})
    def test_unresolved_and_hold(self):
        for action,status in (("enter","unresolved"),("exit","unresolved"),("reverse","unresolved"),("hold","held")):
            self.d["action"]=action
            self.assertEqual(self.run_review()["decisions"][0]["status"],status)
    def test_duplicate_and_mixed_provenance(self):
        with self.assertRaises(ValueError):
            review([self.d,self.d],provenance="synthetic",as_of=self.due)
        with self.assertRaises(ValueError):
            self.run_review(trade_review=dict(status="final",provenance="Webull PaperTrade",trades=[]))

if __name__=="__main__":
    unittest.main()
