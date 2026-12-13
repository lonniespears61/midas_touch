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
    def test_idle_day_still_pays_monthly_costs_and_requires_denominator(self):
        from midas_core.paper_fill_report import closed_session
        day="2026-12-14"
        inventory=dict(account_key="fixture",fills=[],unresolved=[])
        evidence=dict(account_key="fixture",session=day,coverage_verified=True,currency="USD",
                      open_positions={},closing_positions={},all_in_order_fees={})
        costs=dict(complete=True,cost_records=[],monthly_bills=[
            dict(id=k,category=k,actual_amount=v) for k,v in (("subscription",22),("codex_usage",11))])
        def calculate():
            return closed_session(inventory,session=day,provenance="synthetic",settlement=evidence,operating=costs)
        self.assertIsNone(calculate()["true_net_profit"])
        costs["actual_trading_days_in_month"]=22
        self.assertEqual(calculate()["true_net_profit"],"-1.50")
        costs.pop("cost_records")
        self.assertEqual(calculate()["status"],"provisional")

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
