import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock

from midas_core.approved_paper_execution import PaperDecisionRuntime,snapshot_id
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.decision_trade_bridge import DecisionTradeReader
from midas_core.execution_mode import ExecutionMode
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso,_json
from midas_core.trade_opportunity import _id


class DecisionTradeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.now=datetime(2026,12,7,15,tzinfo=timezone.utc)
        self.ledger=ProspectiveLedger(root/"learning.sqlite",provenance="forward_observation",clock=lambda:self.now)
        self.addCleanup(self.ledger.db.close)
        self.db=self.ledger.db
        self.db.executescript("""
            CREATE TABLE pattern_cycle_dispositions(received TEXT,payload TEXT);
            CREATE TABLE pattern_cycle_reevaluations(evaluated_at TEXT,payload TEXT);
            CREATE TABLE pattern_entry_batches(evaluated_at TEXT,payload TEXT);
            CREATE TABLE pattern_forecasts(id TEXT PRIMARY KEY,payload TEXT);
        """)
        self.symbol="SPY261207C00500000"
        self.snap=dict(observed_at=_iso(self.now),account="fixture",equity="500",
                       committed="0",daily_realized_pnl="0",fees=".25",positions=[],
                       ownership_verified=True,open_order_count=0)
        self.read_snapshot=Mock(side_effect=lambda key:self.snap)
        self.bridge=DecisionTradeReader(self.ledger,account="fixture",read_snapshot=self.read_snapshot)
        self.broker=Mock(_account_id="fixture")
        self.broker.owned_quantity.return_value=1
        def submit(e,t,o,v,r,*,authority,before_claim,before_place):
            before_claim()
            before_place()
            self.assertTrue(v["valid"] and r["approved"])
            return o
        self.broker._submit_approved.side_effect=submit
        self.stop=Mock(return_value=False)
        self.auth=Mock(return_value=True)
        self.runtime=PaperDecisionRuntime(self.broker,authority=object(),
            read_decision=self.bridge,read_snapshot=self.read_snapshot,authorized=self.auth,
            stopped=self.stop,suspension=AnomalySuspension(root/"orders.sqlite"),
            clock=lambda:self.now,read_verified_account_mode=lambda account:ExecutionMode.PAPER)

    def record(self,action="BUY",*,batch=False,selected=True,candidate=False,**changes):
        buying=action=="BUY"
        sid=snapshot_id(self.snap)
        d=dict(version="fixture",trade_type="spy_0dte",as_of=_iso(self.now),
               provenance="forward_observation",paper_only=True,order_authorized=False,
               actual_fills=False,action=action,reason="fixture",instrument="exact-option",
               symbol=self.symbol,quantity=1,quantity_unit="contracts",entry_limit=".05",
               exit_reference_bid=".04",exit_cutoff=_iso(self.now+timedelta(hours=1)),
               position_review_id=sid,review_required=False,forecast_id="f",
               estimated_purchase_plus_costs="5.25",evidence_ids=["q","f"])
        d.update(changes)
        d["decision_id"]=_id(d)
        audit=dict(status="account_verified",snapshot_id=sid,mode_evidence_id="mode",
                   budget_status="candidate_funded_and_risk_screened",risk_screen_approved=True,
                   funds_evidence_id="funds",proposed_quantity=1,available_funds="500",
                   available_quantity=0 if buying else 1)
        route=dict(decision=d,context_evidence=audit,reference_id="q",review_required=False,
                   actual_fills=False,order_authorized=False,candidate_only=candidate)
        if d["trade_type"] in ("fmp","buy_hold") and d["symbol"]=="ABC":
            audit["stock_execution"]=dict(verified=True,instrument=d["instrument"],snapshot_id=sid,
                reference_id="q",provider_instrument_id="123",session_kind="regular",
                observed_at=_iso(self.now),session_start=_iso(self.now-timedelta(minutes=1)),
                session_end=_iso(self.now+timedelta(hours=1)))
        forecast=dict(forecast_id="f",profile=dict(instrument=d["instrument"],costs=dict(quantity=1)),
                      reference=dict(evidence_id="q",provenance="forward_observation",
                                     available_at=_iso(self.now),event_at=_iso(self.now)),
                      order_authorized=False,actual_fills=False)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO pattern_forecasts VALUES(?,?)",("f",_json(forecast)))
            if batch:
                payload=dict(selected=d if selected else None,
                             status="next_entry_selected" if selected else "no_supported_funded_entry",
                             candidates=[dict(evaluation=route)])
                self.db.execute("INSERT INTO pattern_entry_batches VALUES(?,?)",(_iso(self.now),_json(payload)))
            else:
                self.db.execute("INSERT INTO pattern_cycle_dispositions VALUES(?,?)",(_iso(self.now),_json(dict(decision=route))))
        return d["decision_id"]

    def test_buy_through_existing_runtime(self):
        key=self.record(batch=True)
        order=self.runtime.execute(key)
        self.assertEqual(order["side"],"buy_to_open")
        self.assertEqual(order["quantity"],1)
        self.assertEqual(order["prediction_ids"],["f"])

    def test_sell_through_existing_runtime(self):
        self.snap["positions"]=[dict(account="fixture",contract_id=self.symbol,quantity=1,available_quantity=1)]
        key=self.record("SELL")
        order=self.runtime.execute(key)
        self.assertEqual(order["side"],"sell_to_close")

    def test_no_trade_hold_and_unselected_do_not_submit(self):
        for key in (self.record("HOLD"),self.record("NO TRADE"),
                    self.record(batch=True,selected=False,reason="unselected"),self.record(candidate=True,reason="candidate")):
            with self.assertRaises(ValueError):
                self.runtime.execute(key)
        self.broker._submit_approved.assert_not_called()

    def test_suspension_and_staleness(self):
        key=self.record()
        self.stop.return_value=True
        with self.assertRaises(ValueError):
            self.runtime.execute(key)
        self.stop.return_value=False
        self.now+=timedelta(seconds=6)
        with self.assertRaises(ValueError):
            self.runtime.execute(key)
        self.broker._submit_approved.assert_not_called()

    def test_unverified_account_and_stock_block(self):
        key=self.record()
        self.snap["account"]="other"
        with self.assertRaises(ValueError):
            self.runtime.execute(key)
        self.snap["account"]="fixture"
        key=self.record(trade_type="fmp",quantity_unit="shares")
        with self.assertRaises(ValueError):
            self.runtime.execute(key)
        self.broker._submit_approved.assert_not_called()

    def test_both_stock_strategies_share_execution(self):
        from importlib import import_module
        payload=import_module("agents.06-barry.webull_paper_orders")._stock_payload
        for kind in ("fmp","buy_hold"):
            with self.subTest(kind=kind):
                key=self.record(trade_type=kind,quantity_unit="shares",symbol="ABC",
                                instrument='equity:["US_STOCK","ABC","verified"]',entry_limit="2")
                order=self.runtime.execute(key)
                self.assertEqual(order["instrument_type"],"stock")
                self.assertEqual(payload(order,"fixture")["instrument_type"],"EQUITY")
                self.assertEqual(payload(order,"fixture")["side"],"BUY")
                self.assertEqual(payload(order,"fixture")["quantity"],"1")
                self.snap["positions"]=[dict(account="fixture",contract_id="ABC",quantity=1,
                    available_quantity=1,instrument_identity='equity:["US_STOCK","ABC","verified"]')]
                key=self.record("SELL",trade_type=kind,quantity_unit="shares",symbol="ABC",
                    instrument='equity:["US_STOCK","ABC","verified"]',exit_reference_bid="2")
                order=self.runtime.execute(key)
                self.assertEqual(payload(order,"fixture")["side"],"SELL")
                self.snap["positions"]=[]
