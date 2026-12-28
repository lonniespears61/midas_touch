import unittest
from copy import deepcopy
from midas_core.ben_rule_suggestions import suggest

class SuggestionTests(unittest.TestCase):
    def setUp(self):
        self.pattern=dict(kind="hypothetical", outcome="positive", group="v|do_nothing|no signal",
            count=2,group_total=3,distinct_days=["2026-12-14","2026-12-15"],
            evidence_ids=["d1","d2"],sum_net_before_overhead="5.00",status="research_lead")
        self.learning=dict(provenance="paper_sandbox",sessions=["2026-12-14","2026-12-15"],
            patterns=[self.pattern],rule_changes_applied=False)
    def test_evidence_and_authority(self):
        p=suggest(self.learning)["suggestions"][0]
        self.assertEqual(p["financial_basis"],"hypothetical")
        self.assertEqual(p["net_before_overhead"],"5.00")
        self.assertEqual(p["observed_fraction"],.6667)
        self.assertEqual(p["evidence_ids"],["d1","d2"])
        self.assertFalse(p["activation_authorized"])
        self.assertEqual(p["status"],"research_only")
    def test_deterministic(self):
        first=suggest(self.learning)
        self.pattern["evidence_ids"].reverse()
        self.pattern["distinct_days"].reverse()
        self.assertEqual(first,suggest(self.learning))
    def test_no_pattern(self):
        self.learning["patterns"]=[]
        self.assertEqual(suggest(self.learning)["suggestions"],[])
    def test_invalid_evidence(self):
        for changes in (dict(count=1),dict(group_total=1),dict(evidence_ids=["d1","d1"]),
                        dict(distinct_days=["2026-12-14"]),dict(sum_net_before_overhead="NaN"),
                        dict(status="active")):
            with self.subTest(changes=changes):
                data=deepcopy(self.learning)
                data["patterns"][0].update(changes)
                with self.assertRaises(ValueError):
                    suggest(data)
    def test_rejection_protects_risk(self):
        self.pattern.update(kind="decision_status",outcome="rejected",sum_net_before_overhead=None)
        p=suggest(self.learning)["suggestions"][0]
        self.assertIn("without weakening",p["research_question"])
        self.assertFalse(p["activation_authorized"])
    def test_realized_separate(self):
        self.pattern.update(kind="trade_episode",outcome="win")
        self.assertEqual(suggest(self.learning)["suggestions"][0]["financial_basis"],"realized_paper")
        self.learning["provenance"]="synthetic"
        self.assertEqual(suggest(self.learning)["suggestions"][0]["financial_basis"],"synthetic")
    def test_duplicate_and_active(self):
        self.learning["patterns"].append(deepcopy(self.pattern))
        with self.assertRaises(ValueError):
            suggest(self.learning)
        self.learning["patterns"].pop()
        self.learning["rule_changes_applied"]=True
        with self.assertRaises(ValueError):
            suggest(self.learning)

if __name__=="__main__":
    unittest.main()
