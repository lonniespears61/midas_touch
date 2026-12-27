import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from midas_core.paper_recovery import migrate
from midas_core.paper_fill_report import fill_inventory

class FillInventoryTests(unittest.TestCase):
    def test_terminal_supersedes_partial_without_double_counting(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"state.db"
            migrate(p)
            with closing(sqlite3.connect(p)) as db,db:
                db.execute("INSERT INTO webull_paper_submissions VALUES ('account','a','finger','c')")
                db.execute("INSERT INTO paper_order_terms VALUES ('account','a','contract','buy_to_open',3)")
                d=dict(client_order_id="c",filled_quantity="1",filled_price="1.20")
                db.execute("INSERT INTO paper_observed_detail VALUES ('account','a',?)",(json.dumps(d),))
                d.update(filled_quantity="2",filled_price="1.25")
                db.execute("INSERT INTO paper_terminal_evidence VALUES ('account','a',?,'time')",(json.dumps(d),))
            report=fill_inventory(p,"account")
            self.assertEqual([r["premium"] for r in report["fills"]],["250.00"])
            self.assertEqual(report["unresolved"],[])
            self.assertIsNone(report["true_net_profit"])
            self.assertEqual(fill_inventory(p,"other")["claim_count"],0)

class SettlementTests(unittest.TestCase):
    def test_actual_prices_and_costs_with_no_fill_or_profit_inference(self):
        from midas_core.paper_fill_report import closed_session
        d="2026-12-07"
        fills=[dict(client_id=k,quantity=1,price=p,contract="A",side=s,state="terminal",
                    filled_time=d+("T16:00:00+00:00" if k=="a" else "T16:02:00+00:00"),approval={"snapshot_id":"test"})
               for k,p,s in (("a","1.25","buy_to_open"),("b","1.50","sell_to_close"))]
        inventory=dict(account_key="fixture",fills=fills,unresolved=[])
        evidence=dict(account_key="fixture",session=d,coverage_verified=True,currency="USD",open_positions={},closing_positions={},
                      all_in_order_fees={"a":".25","b":".25"})
        costs=dict(complete=True,actual_trading_days_in_month=22,cost_records=[],
                   monthly_bills=[dict(id=k,category=k,actual_amount=v) for k,v in (("subscription",22),("codex_usage",0))])
        def calculate():
            return closed_session(inventory,session=d,provenance="synthetic",settlement=evidence,operating=costs)
        self.assertEqual(calculate()["true_net_profit"],"23.50")
        costs["monthly_bills"][1]["actual_amount"]=None
        self.assertIsNone(calculate()["true_net_profit"])
        inventory["unresolved"]=["unknown"]
        self.assertEqual(calculate()["status"],"provisional")


class JimmyAccountReviewTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime
        self.day="2026-12-07"
        self.close=datetime.fromisoformat(self.day+"T21:00:00+00:00")
        self.now=datetime.fromisoformat(self.day+"T21:05:00+00:00")
        self.symbol="SPY261207C00700000"
        self.inventory=dict(account_key="fixture",unresolved=[],fills=[
            dict(client_id=k,quantity=1,price=p,contract=self.symbol,side=s,state="terminal",
                 filled_time=self.day+ts,approval={"snapshot_id":"fixture"})
            for k,p,s,ts in (("a","1.25","buy_to_open","T16:00:00+00:00"),
                             ("b","1.50","sell_to_close","T16:02:00+00:00"))])
        self.evidence=dict(account_key="fixture",session=self.day,currency="USD",
            provenance="synthetic",coverage_verified=True,execution_coverage_verified=True,
            same_session_execution_ids=["a","b"],exercise_or_assignment=False,open_orders=[],
            observed_at=self.now.isoformat(),open_positions={},closing_positions={},
            all_in_order_fees={"a":".25","b":".25"},
            bank=dict(verified=True,nontrade_movements_verified=True,account_key="fixture",
                currency="USD",session=self.day,provenance="synthetic",
                opening_observed_at=self.day+"T14:30:00+00:00",
                closing_observed_at=self.now.isoformat(),opening_bank="500",
                closing_bank="524.50",net_nontrade_movements="0"))
        self.costs=dict(complete=True,actual_trading_days_in_month=22,cost_records=[],
            monthly_bills=[dict(id=k,category=k,actual_amount=v)
                           for k,v in (("subscription",22),("codex_usage",0))])

    def review(self):
        from midas_core.paper_fill_report import jimmy_account_review
        return jimmy_account_review(self.inventory,session=self.day,provenance="synthetic",
            settlement=self.evidence,operating=self.costs,expected_close=self.close,now=self.now)

    def test_bank_and_net_are_not_the_same_measure(self):
        from decimal import Decimal
        from midas_core.jimmy_daily_report import build
        r=self.review()
        self.assertEqual(r["daily_true_net"],"23.50")
        self.assertEqual(r["closing_bank"],"524.50")
        self.assertEqual(Decimal(r["trades"][0]["realized_cost_basis"]),Decimal("125.25"))
        self.assertEqual(Decimal(r["trades"][0]["realized_net"]),Decimal("24.50"))
        result=build(self.now.date(),account_key="fixture",expected_close=self.close,now=self.now,
                     provenance="synthetic",account_review=r)
        self.assertIn("Closing bank: $524.50",result["report"])
        self.assertIn("Daily net profit: $23.50",result["report"])
        self.assertIn("TEST ONLY",result["report"])
        self.assertFalse(result["order_authorized"])

    def test_reconciled_deposit_not_treated_as_profit(self):
        self.evidence["bank"].update(closing_bank="624.50",net_nontrade_movements="100")
        r=self.review()
        self.assertEqual(r["daily_true_net"],"23.50")
        self.assertEqual(r["closing_bank"],"624.50")

    def test_unknown_cost_or_execution_or_balance_suppresses_review(self):
        from copy import deepcopy
        original=deepcopy(self.evidence)
        for change in ({"execution_coverage_verified":False},
                       {"same_session_execution_ids":["a"]},
                       {"exercise_or_assignment":True},
                       {"open_orders":["unresolved"]},
                       {"closing_positions":{self.symbol:1}}):
            self.evidence=deepcopy(original)
            self.evidence.update(change)
            self.assertIsNone(self.review(),change)
        self.evidence=deepcopy(original)
        self.evidence["bank"]["closing_bank"]="525"
        self.assertIsNone(self.review())
        self.evidence=deepcopy(original)
        self.costs["monthly_bills"][1]["actual_amount"]=None
        self.assertIsNone(self.review())

    def test_no_trade_day_requires_reconciled_account_and_costs(self):
        self.inventory["fills"]=[]
        self.evidence.update(same_session_execution_ids=[],all_in_order_fees={})
        self.evidence["bank"]["closing_bank"]="500"
        r=self.review()
        self.assertEqual(r["trades"],[])
        self.assertEqual(r["daily_true_net"],"-1.00")
        self.assertEqual(r["closing_bank"],"500")
        self.evidence["coverage_verified"]=False
        self.assertIsNone(self.review())

    def test_other_instrument_or_future_evidence_not_assumed(self):
        self.inventory["fills"][0]["contract"]="ABC"
        self.assertIsNone(self.review())
        self.inventory["fills"][0]["contract"]=self.symbol
        self.evidence["bank"]["closing_observed_at"]=self.day+"T21:06:00+00:00"
        self.assertIsNone(self.review())


    def test_execution_after_closing_bank_is_not_reconciled(self):
        self.evidence["bank"]["closing_observed_at"]=self.day+"T21:01:00+00:00"
        self.inventory["fills"][1]["filled_time"]=self.day+"T21:03:00+00:00"
        self.assertIsNone(self.review())
