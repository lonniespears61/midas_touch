from contextlib import closing
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from midas_core.approved_paper_execution import snapshot_id
from midas_core.confirmed_trade_state import ConfirmedTradeStateReader,state_profile,VERSION
from midas_core.paper_recovery import migrate
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso
from midas_core.pattern_profit_learning import PatternProfitLearning
from midas_core.trade_opportunity import VerifiedQuote,OptionContract,CostEstimate
from midas_core.trade_pattern_research import Pattern
from midas_core.initial_decisions import decide_from_forecasts

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
O=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
C=CostEstimate("fixture",1,"1",".5",".5")
P=Pattern("DU","D")


class ConfirmedTradeStateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"paper.sqlite3"
        migrate(self.path)
        self.account="fixture-paper"
        self.key=sha256(self.account.encode()).hexdigest()
        self.reader=ConfirmedTradeStateReader(self.path,self.account)
        self.now=T
        self.ledger=ProspectiveLedger(Path(self.temp.name)/"learn.sqlite3",
                                      provenance="synthetic",clock=lambda:self.now)
        self.addCleanup(self.ledger.db.close)
        self.book=PatternProfitLearning(self.ledger)

    def q(self,sec,bid):
        p=Decimal(str(bid))
        return VerifiedQuote(O,"fixture",f"q{sec}",T+sec*S,T+(sec+1)*S,
                             str(p),str(p+Decimal(".01")),10,10,0,"synthetic")

    def snapshot(self,held):
        return dict(account=self.account,equity="500",committed="0",
                    daily_realized_pnl="0",fees="1",ownership_verified=True,
                    open_order_count=0,observed_at=_iso(self.now),
                    positions=[] if not held else [dict(account=self.account,
                        contract_id=O.provider_id,quantity=held,available_quantity=held)])

    def fill(self,oid,action,sec,price,*,prediction_ids=(),quantity=1,partial=False,pending=False):
        side="buy_to_open" if action=="BUY" else "sell_to_close"
        detail=dict(status="FILLED" if not partial else "CANCELLED",
                    client_order_id="client-"+oid,filled_quantity=quantity if not partial else 1,
                    filled_price=str(price),filled_time=_iso(T+sec*S))
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("INSERT INTO webull_paper_submissions VALUES(?,?,?,?)",
                       (self.key,oid,"fingerprint-"+oid,"client-"+oid))
            db.execute("INSERT INTO paper_order_terms VALUES(?,?,?,?,?)",
                       (self.key,oid,O.provider_id,side,quantity))
            db.execute("INSERT INTO paper_approval_evidence VALUES(?,?,?,?)",
                       (self.key,oid,_iso(T+(sec-1)*S),json.dumps(dict(
                        joe_decision_id="decision-"+oid,fingerprint="fingerprint-"+oid,
                        prediction_ids=list(prediction_ids)))))
            if not pending:
                db.execute("INSERT INTO paper_terminal_evidence VALUES(?,?,?,?)",
                           (self.key,oid,json.dumps(detail),_iso(T+(sec+1)*S)))

    def at(self,q):
        self.now=q.available_at+S

    def state(self,q,held,**kw):
        return self.reader(q,self.snapshot(held),self.now,**kw)

    def issue(self,sec,state):
        history=[self.q(sec,".10"),self.q(sec+60,".08"),self.q(sec+120,".10")]
        self.at(history[-1])
        return self.book.issue(history,P,costs=C,max_gap=timedelta(minutes=5),
                    exit_cutoff=T+3600*S,window_sessions=5,min_support=1,trade_state=state)

    def test_confirmed_buy_and_sell_change_condition_and_costs_are_not_guessed(self):
        q=self.q(10,".12")
        self.at(q)
        empty=self.state(q,0)
        self.assertEqual(empty["profile"]["phase"],"flat_no_history")
        self.fill("buy","BUY",20,".10",prediction_ids=["entry-prediction"])
        q=self.q(30,".13")
        self.at(q)
        held=self.state(q,1)
        self.assertEqual(held["profile"]["phase"],"held_after_buy")
        self.assertEqual(held["profile"]["entry_price_relation"],"profit")
        self.assertEqual(held["consumed_prediction_ids"],["entry-prediction"])
        self.assertIsNone(state_profile(held,q,self.now,"entry"))
        self.fill("sell","SELL",40,".15")
        q=self.q(50,".16")
        self.at(q)
        flat=self.state(q,0)
        self.assertEqual(flat["profile"]["phase"],"flat_after_sell")
        self.assertIsNone(flat["prior_realized_net"])
        self.assertEqual(flat["profile"]["prior_gross"],"profit")
        proof=dict(snapshot_id=snapshot_id(self.snapshot(0)),verified=True,
                   evidence_id="reconciled-costs",buy_order_id="buy",sell_order_id="sell",
                   observed_at=_iso(self.now),actual_total_cost="2")
        flat=self.state(q,0,closed_costs=proof)
        self.assertEqual(Decimal(flat["prior_realized_net"]),3)
        self.assertEqual(flat["profile"]["prior_realized"],"profit")
        self.assertEqual(flat["elapsed_since_fill_seconds"],12)
        with self.assertRaises(ValueError):
            self.state(q,1)

    def test_pending_and_terminal_partial_are_not_completed_cycles(self):
        self.fill("buy","BUY",20,".10",pending=True)
        q=self.q(30,".13")
        self.at(q)
        with self.assertRaises(ValueError):
            self.state(q,0)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DELETE FROM webull_paper_submissions")
            db.execute("DELETE FROM paper_order_terms")
            db.execute("DELETE FROM paper_approval_evidence")
        self.fill("partial","BUY",20,".10",quantity=2,partial=True)
        with self.assertRaises(ValueError):
            self.state(q,1)

    def test_prior_action_changes_empirical_cohort_and_links_hold_prediction(self):
        q=self.q(120,".10")
        self.at(q)
        first_state=self.state(q,0)
        first=self.issue(0,first_state)
        f=first["forecasts"][0]
        self.assertEqual(f["profile"]["trade_state"]["phase"],"flat_no_history")
        self.fill("buy","BUY",125,".11",prediction_ids=[f["forecast_id"]])
        q=self.q(180,".16")
        self.at(q)
        self.book.observe(q)
        held=self.state(q,1)
        hold=self.book.hold(first["episode_id"],q,trade_state=held)
        self.assertEqual(hold["forecasts"][0]["profile"]["trade_state"]["phase"],"held_after_buy")
        self.assertEqual(hold["forecasts"][0]["context"]["trade_state"]["last_fill"]["price"],"0.11")
        q=self.q(240,".15")
        self.at(q)
        self.book.observe(q)
        self.fill("sell","SELL",245,".15")
        q=self.q(420,".10")
        self.at(q)
        reentry=self.state(q,0)
        second=self.issue(300,reentry)
        forecast=second["forecasts"][0]
        self.assertEqual(forecast["profile"]["trade_state"]["phase"],"flat_after_sell")
        # A completed different-state sample cannot be recycled as reentry evidence.
        self.assertEqual(forecast["estimate"]["resolved"],0)
        self.assertIsNone(forecast["estimate"]["probabilities"])
        q=self.q(480,".20")
        self.at(q)
        self.book.observe(q)
        q=self.q(540,".19")
        self.at(q)
        self.book.observe(q)
        q=self.q(720,".10")
        self.at(q)
        third_state=self.state(q,0)
        third=self.issue(600,third_state)["forecasts"][0]
        self.assertEqual(third["estimate"]["resolved"],1)
        self.assertEqual(Decimal(third["estimate"]["probabilities"]["profit"]),1)
        self.assertEqual(Decimal(third["estimate"]["expected_net"]),6)
        self.assertFalse(third["actual_fills"])
        # Joe requires the same confirmed state, even with a positive forecast.
        profile=third["profile"]
        rule=dict(rule_id="fixture-rule",evidence_id="fixture-development",
                  trade_type="spy_0dte",instrument=O.instrument,provenance="synthetic",
                  frozen_at=_iso(T+550*S),profile=profile)
        context=dict(trade_type="spy_0dte",rule=rule,entry_budget="20",trade_state=third_state,
                     position=dict(paper_only=True,provenance="synthetic",instrument=O.instrument,
                         review_id=third_state["snapshot_id"],coverage_verified=True,
                         observed_at=_iso(self.now),quantity=0,available_quantity=0))
        def decide():
            return decide_from_forecasts(q,[third],as_of=self.now,provenance="synthetic",
                      scope_id="verified-fixture",costs=C,max_gap=timedelta(minutes=5),
                      exit_cutoff=T+3600*S,context=context)["decision"]
        self.assertEqual(decide()["action"],"BUY")
        context["trade_state"]=None
        self.assertEqual(decide()["reason"],"confirmed_trade_state_unknown")

    def test_post_fill_review_on_original_fresh_quote_no_added_observation(self):
        q=self.q(120,".10")
        self.at(q)
        first=self.issue(0,self.state(q,0))
        entry=first["forecasts"][0]
        self.fill("buy","BUY",123,".11",prediction_ids=[entry["forecast_id"]])
        self.now=T+124*S
        held=self.state(q,1)
        self.assertEqual(held["profile"]["phase"],"held_after_buy")
        h=self.book.hold(first["episode_id"],q,trade_state=held)
        self.assertEqual(h["status"],"hold_comparison")
        self.assertEqual(h["forecasts"][0]["profile"]["trade_state"]["phase"],"held_after_buy")
        self.assertEqual(self.book.report(first["episode_id"])["episode"]["observations"],0)
        self.fill("sell","SELL",124,".12")
        self.now=T+125*S
        flat=self.state(q,0)
        history=[self.q(0,".10"),self.q(60,".08"),q]
        r=self.book.issue(history,P,costs=C,max_gap=timedelta(minutes=5),
                      exit_cutoff=T+3600*S,window_sessions=5,min_support=1,
                      trade_state=flat,reevaluate=True)
        self.assertEqual(r["status"],"entry_trigger_already_consumed")
        self.now=T+126*S
        with self.assertRaises(ValueError):
            self.state(q,0)

    def test_existing_cycle_reevaluates_confirmed_fill_without_new_capture(self):
        import test_trade_opportunity_bridge as fixtures
        from midas_core.pattern_learning_cycle import PatternLearningCycle
        source=fixtures.SnapshotBridgeTests()
        source.setUp()
        self.addCleanup(source.doCleanups)
        scope=source.scope(O)
        cycle=PatternLearningCycle(self.ledger,source.path,scope,
                    session_kind="regular",start=T,exit_cutoff=T+3600*S,
                    patterns=[P],costs=C,max_gap=timedelta(minutes=5),
                    window_sessions=5,min_support=1)
        for minute,bid,ask in [(0,".10",".11"),(1,".08",".09"),(2,".10",".11")]:
            source.capture(minute,bid,ask,scope=scope)
        quantity=0
        def context(q,now):
            state=self.reader(q,self.snapshot(quantity),now)
            return dict(trade_type="spy_0dte",rule=None,trade_state=state,
                        position=dict(paper_only=True,provenance="synthetic",
                            instrument=O.instrument,review_id=state["snapshot_id"],
                            coverage_verified=True,observed_at=_iso(now),
                            quantity=quantity,available_quantity=quantity))
        self.now=T+122*S
        initial=cycle.tick(decision_context=context)
        self.assertEqual(initial["processed"],3)
        ident=self.ledger.db.execute("SELECT id FROM pattern_episodes").fetchone()[0]
        original=cycle.book.report(ident)
        forecast=original["forecasts"][0]["forecast"]
        self.assertEqual(forecast["profile"]["trade_state"]["phase"],"flat_no_history")
        self.fill("buy","BUY",123,".11",prediction_ids=[forecast["forecast_id"]])
        quantity=1
        self.now=T+124*S
        r=cycle.tick(decision_context=context)
        self.assertEqual(r["processed"],0)
        self.assertEqual(len(r["reevaluations"]),1)
        self.assertEqual(r["forecast_statuses"]["hold_comparison"],1)
        report=cycle.book.report(ident)
        holds=[x["forecast"] for x in report["forecasts"] if x["forecast"]["profile"]["stage"]=="hold"]
        self.assertEqual(len(holds),1)
        self.assertEqual(holds[0]["profile"]["trade_state"]["phase"],"held_after_buy")
        self.assertEqual(holds[0]["reference"],forecast["reference"])
        self.assertEqual(report["episode"]["observations"],0)
        self.assertFalse(r["decisions"][0]["order_authorized"])
        self.now=T+125*S
        self.assertEqual(cycle.tick(decision_context=context)["decisions"],[])
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],3)
