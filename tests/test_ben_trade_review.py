import unittest
from midas_core.ben_trade_review import review

class BenTradeReviewTests(unittest.TestCase):
    def setUp(self):
        def fill(key, side, price, minute):
            return dict(client_id=key, contract="SPY", side=side, quantity=1, price=price,
                        filled_time=f"2026-12-07T15:{minute}:00+00:00", state="terminal",
                        approval=dict(joe_decision_id=key, prediction_ids=["p"]))
        self.inv = dict(account_key="fixture", unresolved=[], incomplete_lineage=[],
                        fills=[fill("entry","buy_to_open",".05","01"),fill("exit","sell_to_close",".08","02")],
                        zero_fills=[])
        self.settle = dict(account_key="fixture",session="2026-12-07",coverage_verified=True,
                           currency="USD",open_positions={},closing_positions={},
                           all_in_order_fees={"entry":".25","exit":".25"})
        self.operating = dict(complete=True,actual_trading_days_in_month=22,
                              monthly_bills=[dict(category="subscription",id="s",actual_amount=20),
                                             dict(category="codex_usage",id="c",actual_amount=2)],
                              cost_records=[dict(id="i",actual_amount=".15")])
    def compute(self):
        return review(self.inv,session="2026-12-07",provenance="synthetic",
                      settlement=self.settle,operating=self.operating)
    def test_win_and_daily_overhead(self):
        r=self.compute()
        self.assertEqual(r["status"],"final")
        self.assertEqual(r["wins"],1)
        self.assertEqual(r["daily"]["true_net_profit"],"1.35")
        self.assertEqual(r["trades"][0]["net_before_operating_costs"],"2.50")
        self.assertEqual(r["trades"][0]["prediction_ids"],["p"])
        self.assertEqual(r["provenance"],"synthetic")
    def test_loss(self):
        self.inv["fills"][1]["price"]=".03"
        self.assertEqual(self.compute()["losses"],1)
    def test_missing_fees_or_unresolved(self):
        del self.settle["all_in_order_fees"]["entry"]
        self.assertIsNone(self.compute()["wins"])
        self.settle["all_in_order_fees"]["entry"]=".25"
        self.inv["unresolved"]=["unknown"]
        self.assertEqual(self.compute()["trades"],[])
    def test_cancel_cost(self):
        self.inv["zero_fills"]=[dict(client_id="cancel",approved_at="2026-12-07T15:03:00+00:00")]
        self.settle["all_in_order_fees"]["cancel"]=".05"
        r=self.compute()
        self.assertEqual(r["unattributed_order_costs"],"0.05")
        self.assertEqual(r["daily"]["true_net_profit"],"1.30")
    def test_idle_day(self):
        self.inv["fills"]=[]
        self.settle["all_in_order_fees"]={}
        r=self.compute()
        self.assertEqual(r["wins"],0)
        self.assertEqual(r["daily"]["true_net_profit"],"-1.15")
    def test_tied_fill_times(self):
        self.inv["fills"][1]["filled_time"]=self.inv["fills"][0]["filled_time"]
        self.assertEqual(self.compute()["status"],"provisional")

if __name__=="__main__":
    unittest.main()
