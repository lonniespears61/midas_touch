"""A simulated settlement through the production paper boundaries. No network."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone, timedelta
from importlib import import_module
from pathlib import Path
from time import time_ns
from unittest.mock import Mock, patch

from midas_core.approved_paper_execution import PaperDecisionRuntime, snapshot_id
from midas_core.paper_fill_report import fill_inventory, closed_session

adapter = import_module("agents.06-barry.webull_paper_orders")


def response(value):
    return Mock(status_code=200, json=Mock(return_value=value))


class ChainTests(unittest.TestCase):
    def test_round_trip_costs_and_lineage(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(adapter,"create_trade_client") as make, \
                patch.object(adapter,"read_option_quote") as quote, \
                patch("midas_core.webull_paper.select_paper_account",return_value={"account_id":"fixture"}):
            journal=Path(tmp)/"paper.sqlite"
            acct=hashlib.sha256(b"fixture").hexdigest()
            sdk=make.return_value.order_v3
            sdk.list_order_open.return_value=response({"data":[]})
            quote.side_effect=lambda *a:dict(bid=".04",ask=".05",delay_minutes=0,
                                             quote_time=time_ns()//1_000_000)
            sdk.place_order.side_effect=lambda account,orders:response(
                {"client_order_id":orders[0]["client_order_id"]})
            contract="SPY261207C00500000"
            now=datetime(2026,12,7,15,tzinfo=timezone.utc)
            runtime=PaperDecisionRuntime.for_paper_account("fixture",journal,
                read_decision=lambda k:decision,read_snapshot=lambda k:snap,
                stopped=lambda:False,authorized=lambda *a:True,clock=lambda:now)
            for action,price in (("enter",".05"),("exit",".08")):
                closing_trade=action=="exit"
                pos=dict(account="fixture",contract_id=contract,quantity=1,available_quantity=1)
                snap=dict(account="fixture",observed_at=now.isoformat(),equity="1000",
                          capital_evidence=dict(authorized=100,uncommitted=95,buying_power=90,
                                                held_risk=5 if closing_trade else 0,pending_risk=0,
                                                coverage_verified=True),
                          committed="5" if closing_trade else "0",daily_realized_pnl="0",
                          fees=".25",positions=[pos] if closing_trade else [],
                          ownership_verified=True,open_order_count=0)
                decision=dict(id=action,action=action,snapshot_id=snapshot_id(snap),
                              paper_account_id="fixture",paper_only=True,origin="forward_paper",
                              timestamp=now.isoformat(),contract_id=contract,quantity=1,
                              reason="simulation",rules_version="fixture",limit_price=price,
                              prediction_ids=["prediction"],jones_ids=["observation"])
                sdk.preview_order.return_value=response(dict(estimated_cost=".25" if closing_trade else "5.25",
                                                               estimated_transaction_fee=".25"))
                submitted=runtime.execute(action)
                self.assertIsNone(submitted["fill_price"])
                sdk.get_order_detail.return_value=response({"orders":[dict(
                    client_order_id=submitted["client_order_id"],status="FILLED",order_id="mock-"+action,
                    quantity="1",filled_quantity="1",filled_price=price,filled_time=now.isoformat(),
                    commission=".10",fees=".15")]})
                self.assertTrue(runtime.broker.reconcile_submissions()[0]["resolved"])
                now+=timedelta(minutes=2)
            self.assertEqual(len(fill_inventory(journal,acct,account_id="wrong")["incomplete_lineage"]),2)
            inv=fill_inventory(journal,acct,account_id="fixture")
            self.assertEqual(inv["incomplete_lineage"],[])
            self.assertEqual(len(inv["fills"]),2)
            fees={f["client_id"]:".25" for f in inv["fills"]}
            settlement=dict(account_key=acct,session="2026-12-07",coverage_verified=True,
                            currency="USD",open_positions={},closing_positions={},all_in_order_fees=fees)
            operating=dict(complete=True,actual_trading_days_in_month=22,
                           monthly_bills=[dict(category=k,id=k,actual_amount=v)
                                          for k,v in (("subscription",20),("codex_usage",2))],
                           cost_records=[dict(id="usage",actual_amount=".15")])
            def compute():
                return closed_session(inv,session=settlement["session"],provenance="Webull PaperTrade",
                                      settlement=settlement,operating=operating)
            self.assertEqual(compute()["true_net_profit"],"1.35")
            inv["zero_fills"].append(dict(client_id="cancel",approved_at=now.isoformat(),reported_fees=".05"))
            self.assertIsNone(compute()["true_net_profit"])
            for price in (None,"0","NaN"):
                fees["cancel"]=price
                self.assertIsNone(compute()["true_net_profit"])
            fees["cancel"]=".05"
            self.assertEqual(compute()["true_net_profit"],"1.30")
            inv["zero_fills"].clear()
            del fees["cancel"]
            key=next(iter(fees))
            fees[key]=".10"
            self.assertIsNone(compute()["true_net_profit"])
            fees[key]=".25"
            operating["cost_records"]*=2
            with self.assertRaises(ValueError):
                compute()
            operating["cost_records"].pop()
            with closing(sqlite3.connect(journal)) as db,db:
                raw=db.execute("SELECT detail FROM paper_terminal_evidence WHERE order_id='exit/order'").fetchone()[0]
                changed=dict(json.loads(raw),order_id="mock-enter")
                db.execute("UPDATE paper_terminal_evidence SET detail=? WHERE order_id='exit/order'",
                           (json.dumps(changed),))
            inv=fill_inventory(journal,acct,account_id="fixture")
            self.assertEqual(inv["incomplete_lineage"],["exit/order"])
            self.assertIsNone(compute()["true_net_profit"])
            with closing(sqlite3.connect(journal)) as db,db:
                db.execute("UPDATE paper_terminal_evidence SET detail=? WHERE order_id='exit/order'",(raw,))
                raw=db.execute("SELECT metadata FROM paper_approval_evidence WHERE order_id='enter/order'").fetchone()[0]
                approval=json.loads(raw)
                approval["risk_inputs"]=["wrong"]
                db.execute("UPDATE paper_approval_evidence SET metadata=? WHERE order_id='enter/order'",
                           (json.dumps(approval),))
            inv=fill_inventory(journal,acct,account_id="fixture")
            self.assertEqual(inv["incomplete_lineage"],["enter/order"])
            self.assertIsNone(compute()["true_net_profit"])
