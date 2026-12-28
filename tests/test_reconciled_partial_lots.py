"""Verified partial fills and remaining lots through the existing decision path."""
from contextlib import closing
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
import sqlite3
import unittest

from agents.agent_03_warren.risk import Warren
from midas_core.confirmed_trade_state import state_profile
from midas_core.execution_mode import ExecutionMode
from midas_core.initial_decisions import decide_from_forecasts
from midas_core.pattern_profit_learning import HoldingCandidate
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import CostEstimate
from midas_core.verified_decision_context import VerifiedDecisionContext
from midas_core.webull_account_snapshot import snapshot_id
import test_stock_holding_review as stocks

T,S,E=stocks.T,stocks.S,stocks.E


class PartialLotTests(unittest.TestCase):
    def setUp(self):
        self.f=stocks.StockTradeStateTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.rows=[]

    def execution(self,xid,oid,sec,quantity,price,allocations=(),cost=None):
        self.rows.append(dict(execution_id=xid,order_id=oid,quantity=quantity,price=price,
                    filled_at=_iso(T+sec*S),
                    allocations=[dict(buy_execution_id=k,quantity=v) for k,v in allocations],
                    allocated_cost=cost))

    def history(self):
        self.f.fill("buy-a","BUY",20,"1.80",quantity=5,partial=True)
        self.execution("a","buy-a",20,1,"1.80")
        self.f.fill("buy-b","BUY",30,"3.00",quantity=3)
        # Independent execution history can contain more than one fill per
        # order. Its weighted price must match the terminal cumulative price.
        with closing(sqlite3.connect(self.f.f.path)) as db,db:
            db.execute("UPDATE paper_approval_evidence SET approved_at=? WHERE order_id=?",
                       (_iso(T+25*S),"buy-b"))
        self.execution("b1","buy-b",27,1,"2.00")
        self.execution("b2","buy-b",30,2,"3.50")
        self.f.fill("sell-a","SELL",40,"4.00",quantity=3,partial=True)
        # Verified actual lot selection, deliberately not FIFO.
        self.execution("s1","sell-a",40,1,"4.00",[("b2",1)],".25")

    def proof(self,snapshot):
        return dict(account=self.f.f.account,snapshot_id=snapshot_id(snapshot),
                    instrument=E.instrument,verified=True,evidence_id="fixture-executions",
                    observed_at=_iso(self.f.f.now),executions=deepcopy(self.rows))

    def state(self,q,held,proof=None):
        snap=self.f.snapshot(held)
        return self.f.f.reader(q,snap,self.f.f.now,stock_history=self.f.proof(snap),
                               lot_evidence=self.proof(snap) if proof is None else proof)

    def test_partial_buy_and_sale_preserve_verified_residual_lots(self):
        self.history()
        q=self.f.q(50,"3.60")
        s=self.state(q,3)
        self.assertEqual(s["quantity"],3)
        self.assertEqual(s["profile"]["phase"],"held_after_partial_sale")
        self.assertEqual(s["profile"]["last_order_fill"],"partial")
        self.assertEqual(s["profile"]["lot_count"],"multiple")
        self.assertEqual(s["profile"]["prior_realized"],"profit")
        self.assertEqual(Decimal(s["remaining_gross_basis"]),Decimal("7.30"))
        self.assertEqual(Decimal(s["prior_realized_net"]),Decimal(".25"))
        self.assertEqual(s["realized_basis"],"last_sale_execution")
        self.assertEqual({x["execution_id"]:x["quantity"] for x in s["remaining_lots"]},
                         {"a":1,"b1":1,"b2":1})
        self.assertEqual(s["last_fill"]["requested_quantity"],3)
        self.assertEqual(s["last_fill"]["quantity"],1)
        self.assertEqual(s["consumed_prediction_ids"],
                         ["prediction-buy-a","prediction-buy-b","prediction-sell-a"])
        self.assertIsNone(state_profile(s,q,self.f.f.now,"entry"))
        self.assertEqual(state_profile(s,q,self.f.f.now,"hold"),s["profile"])
        self.f.fill("sell-b","SELL",60,"3.00",quantity=3)
        self.execution("s2","sell-b",60,3,"3.00",[("a",1),("b1",1),("b2",1)])
        q=self.f.q(70,"3.10")
        flat=self.state(q,0)
        self.assertEqual(flat["profile"]["phase"],"flat_after_sell")
        self.assertEqual(flat["profile"]["prior_gross"],"profit")
        self.assertEqual(flat["profile"]["prior_realized"],"unknown")
        self.assertIsNone(flat["prior_realized_net"])
        self.assertEqual(flat["remaining_lots"],[])
        self.assertEqual(state_profile(flat,q,self.f.f.now,"entry"),flat["profile"])

    def test_reject_incomplete_or_conflicting_execution_proof(self):
        self.history()
        q=self.f.q(50,"3.60")
        proof=self.proof(self.f.snapshot(3))
        with self.assertRaises(ValueError):
            self.state(q,2)
        for change in ("missing","duplicate","wrong_price","overallocate","wrong_snapshot","wrong_clock","unverified"):
            bad=deepcopy(proof)
            if change=="missing":
                bad["executions"].pop(1)
            elif change=="duplicate":
                bad["executions"][1]["execution_id"]="a"
            elif change=="wrong_price":
                bad["executions"][2]["price"]="3.51"
            elif change=="overallocate":
                bad["executions"][-1]["allocations"]=[dict(buy_execution_id="b2",quantity=3)]
            elif change=="wrong_snapshot":
                bad["snapshot_id"]="other"
            elif change=="wrong_clock":
                bad["executions"][1]["filled_at"]=_iso(T+19*S)
            else:
                bad["verified"]=False
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.state(q,3,bad)

    def test_pending_order_never_becomes_completed_lot_state(self):
        self.history()
        self.f.f.fill("pending","BUY",45,"3.00",quantity=1,pending=True)
        q=self.f.q(50,"3.60")
        with self.assertRaisesRegex(ValueError,"Unresolved paper claim"):
            self.state(q,3)

    def test_residual_quantity_conditions_independent_stock_hold_and_joe(self):
        self.history()
        q=self.f.q(50,"3.60")
        first=self.state(q,3)
        costs=CostEstimate("fixture",3,".10",".10",".10")
        candidate=HoldingCandidate("","D",".10")
        book=self.f.f.book
        def issue(q,state):
            return book.issue([q],candidate,costs=costs,max_gap=timedelta(minutes=5),
                    exit_cutoff=T+3600*S,window_sessions=5,min_support=1,trade_state=state)
        initial=issue(q,first)["forecasts"][0]
        self.assertEqual(initial["profile"]["trade_state"]["phase"],"held_after_partial_sale")
        q=self.f.q(80,"3.50")
        book.observe(q)
        q=self.f.q(110,"3.70")
        now=self.f.f.now
        snap=self.f.snapshot(3)
        sid=snapshot_id(snap)
        def bound(**extra):
            return dict(account=self.f.f.account,snapshot_id=sid,verified=True,
                       evidence_id="fixture-proof",observed_at=_iso(now),**extra)
        profile=initial["profile"]
        rule=dict(rule_id="fixture-residual-rule",evidence_id="fixture-development",
                  trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                  frozen_at=_iso(T+90*S),profile=profile)
        evidence=dict(snapshot_id=sid,trade_type="buy_hold",rule=rule,
                    account_mode=bound(mode=ExecutionMode.PAPER),
                    stock_history=self.f.proof(snap),lot_evidence=self.proof(snap),
                    hold_state=bound(reference_id=q.evidence_id,instrument=E.instrument,
                                     quantity=3,profile=profile))
        adapter=VerifiedDecisionContext(account=self.f.f.account,read_snapshot=lambda _:snap,
                    read_evidence=lambda *_:evidence,warren=Warren(),read_trade_state=self.f.f.reader)
        ctx=adapter(q,now)
        self.assertEqual(ctx["trade_state"]["quantity"],3)
        current=issue(q,ctx["trade_state"])["forecasts"][0]
        self.assertEqual(current["estimate"]["resolved"],1)
        result=decide_from_forecasts(q,[current],as_of=now,provenance="synthetic",
                    scope_id="fixture-proof",costs=costs,max_gap=timedelta(minutes=5),
                    exit_cutoff=T+3600*S,context=ctx)["decision"]
        self.assertEqual(result["action"],"SELL",result)
        self.assertEqual(result["quantity"],3)
        self.assertEqual(Decimal(result["expected_incremental_net"]),Decimal("-.40"))
        self.assertFalse(result["order_authorized"])
        self.assertIsNone(result["expected_net"])
