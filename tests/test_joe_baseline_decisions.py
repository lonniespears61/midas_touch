import unittest
from datetime import datetime, timedelta, timezone
from copy import deepcopy

from midas_core.joe_baseline_decisions import propose, VERSION

class BaselineDecisionTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,14,15,0,2,tzinfo=timezone.utc)
        self.contract="SPY261214C00600000"
        self.record=dict(provenance="synthetic",delay_minutes=0,
            prediction=dict(prediction_id="p",predicted_at=self.now.isoformat(),
                            decision="prediction",direction="up",symbols=["SPY"]),
            jones=dict(id="j",symbol="SPY",received_at=(self.now-timedelta(seconds=1)).isoformat(),
                       timeframes=[dict(last_timestamp="2026-12-14T14:59:00+00:00",
                                        timeframe_minutes=1,bars=5,trend="up",last_close=600)]))
        self.quotes=dict(session_check_passed=True,options={self.contract:self.quote(self.now,self.contract)})
        self.position=dict(contract_id=self.contract,quantity=1,available_quantity=1,
                           ownership_verified=True,paper_only=True,strategy=VERSION,
                           entry_at=self.now.isoformat(),prediction_ids=["p"],jones_ids=["j"])
    def quote(self,now,contract):
        return dict(symbol=contract,quote_time=int(now.timestamp()*1000),
                    received_at=now.isoformat(),delay_minutes=0,bid=".04",ask=".05",
                    bid_size=1,ask_size=1)
    def run_proposal(self,**overrides):
        args=dict(now=self.now,quotes=self.quotes,position_coverage_verified=True,
                  entry_already_recorded=False,estimated_round_trip_cost=".50")
        args.update(overrides)
        return propose(self.record,**args)
    def test_entry(self):
        r=self.run_proposal()
        self.assertEqual(r["decision"]["action"],"enter")
        self.assertEqual(r["contract_id"],self.contract)
        self.assertEqual(r["break_even_exit_bid"],"0.055")
        self.assertIsNone(r["expected_net_profit"])
        self.assertFalse(r["order_authorized"])
        self.assertTrue(r["research_only"])
    def test_put(self):
        contract=self.contract.replace("C","P")
        self.record["prediction"]["direction"]="down"
        self.record["jones"]["timeframes"][0]["trend"]="down"
        r=self.run_proposal(quotes=dict(session_check_passed=True,options={contract:self.quote(self.now,contract)}))
        self.assertEqual(r["contract_id"],contract)
        self.assertEqual(r["decision"]["action"],"enter")
    def test_abstain_on_missing_evidence(self):
        for args in (dict(entry_already_recorded=True),dict(entry_already_recorded=None),
                     dict(position_coverage_verified=False),dict(quotes=None),
                     dict(estimated_round_trip_cost=None),dict(now=self.now+timedelta(minutes=1))):
            with self.subTest(args=args):
                self.assertEqual(self.run_proposal(**args)["decision"]["action"],"do_nothing")
    def test_bad_quotes(self):
        for changes in (dict(ask_size=0),dict(ask_size=None),dict(delay_minutes=15),
                        dict(quote_time=int(self.now.timestamp()*1000)-6000),
                        dict(symbol="wrong"),dict(ask="NaN")):
            q=deepcopy(self.quotes)
            q["options"][self.contract].update(changes)
            self.assertEqual(self.run_proposal(quotes=q)["decision"]["action"],"do_nothing")
    def test_mismatch_and_lookahead(self):
        self.record["jones"]["timeframes"][0]["trend"]="down"
        self.assertEqual(self.run_proposal()["decision"]["action"],"do_nothing")
        self.record["jones"]["timeframes"][0]["trend"]="up"
        self.record["prediction"]["predicted_at"]=(self.now+timedelta(seconds=1)).isoformat()
        self.assertEqual(self.run_proposal()["decision"]["action"],"do_nothing")
    def test_hold_and_exit(self):
        r=self.run_proposal(now=self.now+timedelta(minutes=5),position=self.position)
        self.assertEqual(r["decision"]["action"],"hold")
        end=self.now+timedelta(minutes=15)
        r=self.run_proposal(now=end,position=self.position,
            quotes=dict(options={self.contract:self.quote(end,self.contract)}))
        self.assertEqual(r["decision"]["action"],"exit")
        self.assertEqual(r["reference_limit_price"],"0.04")
        self.assertFalse(r["order_authorized"])
    def test_exit_missing_bid(self):
        r=self.run_proposal(now=self.now+timedelta(minutes=15),position=self.position)
        self.assertEqual(r["decision"]["action"],"do_nothing")
        self.assertIn("manual review",r["decision"]["reason"])
    def test_unverified_position(self):
        self.position["ownership_verified"]=False
        r=self.run_proposal(position=self.position)
        self.assertEqual(r["decision"]["action"],"do_nothing")

if __name__=="__main__":
    unittest.main()
