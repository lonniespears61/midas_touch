import unittest
from midas_core.newsboy_ben_report import build

class NewsboyReportTests(unittest.TestCase):
    def setUp(self):
        self.day="2026-12-14"
        self.now=self.day+"T23:00:00Z"
        self.trade=dict(session=self.day,provenance="synthetic",status="final",wins=0,losses=0,breakeven=0,
                        trades=[],daily=dict(session=self.day,provenance="synthetic",status="final",
                        gross_realized_pnl="0",actual_order_costs="0",true_net_profit="-1.50"))
        self.session=dict(day=self.day,prediction_grades=[],decision_review=dict(provenance="synthetic",decisions=[]),trade_review=self.trade)
    def report(self, sessions=None, **kwargs):
        return build(self.day,[self.session] if sessions is None else sessions,
                     provenance="synthetic",as_of=self.now,**kwargs)
    def test_idle_costs(self):
        r=self.report()
        self.assertIn("net -1.50",r["report"])
        self.assertIn("Verified no closed trades",r["report"])
        self.assertIn("not met",r["report"])
        self.assertIn("TEST ONLY",r["report"])
    def test_unverified_not_idle(self):
        self.trade["status"]="provisional"
        r=self.report()
        self.assertEqual(r["financial_status"],"provisional")
        self.assertIn("unverified; reconciliation pending",r["report"])
        self.assertNotIn("Verified no closed trades",r["report"])
    def test_missing_session(self):
        self.assertIn("not a verified idle day",self.report([])["report"])
    def test_operational_status(self):
        text=self.report(operational=dict(stopped=True,anomalies=2,unresolved_orders=1))["report"]
        self.assertIn("Trading stop: latched",text)
        self.assertIn("Anomalies: 2",text)
        self.assertIn("Unresolved orders: 1",text)
        self.assertIn("Feed errors: unverified",text)
    def test_prediction_and_learning(self):
        sessions=[]
        for i,day in enumerate(["2026-12-11",self.day]):
            p=dict(provenance="synthetic",prediction_id="p",predicted_at=day+"T15:00:00Z",
                   due_at=day+"T15:15:00Z",rules_version="v",diagnostic="SPY_midpoint_15m",
                   direction_outcome="unsuccessful",quote_ids=[f"a{i}",f"b{i}"])
            sessions.append(dict(day=day,prediction_grades=[p]))
        r=self.report(sessions)
        self.assertIn("0/1 (0.0%)",r["report"])
        self.assertIn("additional independent confirmation",r["report"])
        self.assertIn("Rule changes applied: none",r["report"])
    def test_trade_and_decision(self):
        at=self.day+"T15:00:00Z"
        end=self.day+"T15:15:00Z"
        self.trade.update(wins=1,trades=[dict(trade_id="t",entry_at=at,exit_at=end,
                            net_before_operating_costs="13.00",outcome="win")])
        self.trade["daily"].update(gross_realized_pnl="14",actual_order_costs="1",true_net_profit="11.50")
        self.session["decision_review"]["decisions"]=[dict(decision_id="d",timestamp=at,
            rules_version="v",action="enter",reason="signal",status="executed",
            opportunity="unknown",hypothetical=dict(status="unknown",net=None))]
        r=self.report()["report"]
        self.assertIn("net 11.50",r)
        self.assertIn("difference +1.50; met",r)
        self.assertIn("executed 1",r)
    def test_mixed_provenance(self):
        self.trade["provenance"]="Webull PaperTrade"
        with self.assertRaises(ValueError):
            self.report()
    def test_bad_operational_count(self):
        with self.assertRaises(ValueError):
            self.report(operational={"anomalies":-1})

if __name__=="__main__":
    unittest.main()
