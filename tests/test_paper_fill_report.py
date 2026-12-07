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
