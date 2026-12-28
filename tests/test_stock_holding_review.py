"""Confirmed stock feedback and complete account coverage through existing Joe."""
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import unittest

from agents.agent_03_warren.risk import Warren
from midas_core.confirmed_trade_state import state_profile
from midas_core.execution_mode import ExecutionMode
from midas_core.holding_review import verified_inventory,review_inventory
from midas_core.pattern_learning_service import PatternLearningService,VERSION
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import EquityInstrument,VerifiedQuote
from midas_core.verified_decision_context import VerifiedDecisionContext
from midas_core.webull_account_snapshot import snapshot_id
import test_confirmed_trade_state as trades
import test_pattern_learning_cycle as cycles

T,S,E=cycles.T,cycles.S,cycles.E
OTHER=EquityInstrument("XYZ","US_STOCK","other-listing")


class StockTradeStateTests(unittest.TestCase):
    def setUp(self):
        self.f=trades.ConfirmedTradeStateTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def q(self,sec,bid):
        q=VerifiedQuote(E,"fixture",f"stock-{sec}",T+sec*S,T+(sec+1)*S,
                        str(bid),str(Decimal(str(bid))+Decimal(".01")),100,100,0,"synthetic")
        self.f.at(q)
        return q

    def snapshot(self,held):
        s=self.f.snapshot(0)
        if held:
            s["positions"]=[dict(account=self.f.account,contract_id=E.provider_id,
                                 instrument_identity=E.instrument,quantity=held,available_quantity=held)]
        return s

    def proof(self,s):
        return dict(account=self.f.account,snapshot_id=snapshot_id(s),
                    instrument=E.instrument,verified=True,complete_from_flat=True,
                    evidence_id="verified-stock-history",observed_at=_iso(self.f.now))

    def fill(self,oid,action,sec,price,quantity=3,partial=False):
        # Test only normalized reconciled stock evidence, not a broker schema.
        self.f.fill(oid,action,sec,price,quantity=quantity,partial=partial,
                    prediction_ids=["prediction-"+oid])
        with closing(sqlite3.connect(self.f.path)) as db,db:
            db.execute("UPDATE paper_order_terms SET contract=?,side=? WHERE order_id=?",
                       (E.provider_id,action.lower(),oid))
            encoded=db.execute("SELECT metadata FROM paper_approval_evidence WHERE order_id=?",(oid,)).fetchone()[0]
            metadata=json.loads(encoded)
            metadata["instrument_identity"]=E.instrument
            db.execute("UPDATE paper_approval_evidence SET metadata=? WHERE order_id=?",
                       (json.dumps(metadata),oid))

    def state(self,q,held,**kw):
        snapshot=self.snapshot(held)
        return self.f.reader(q,snapshot,self.f.now,stock_history=self.proof(snapshot),**kw)

    def test_stock_buy_hold_sell_reentry_uses_share_multiplier_and_confirmed_history(self):
        q=self.q(10,"2.20")
        self.assertEqual(self.state(q,0)["profile"]["phase"],"flat_no_history")
        self.fill("buy","BUY",20,"2.20")
        q=self.q(30,"2.50")
        s=self.state(q,3)
        self.assertEqual(s["profile"]["phase"],"held_after_buy")
        self.assertEqual(s["profile"]["entry_price_relation"],"profit")
        self.assertEqual(s["last_fill"]["quantity"],3)
        self.assertEqual(s["consumed_prediction_ids"],["prediction-buy"])
        self.assertIsNone(state_profile(s,q,self.f.now,"entry"))
        self.fill("sell","SELL",40,"2.50")
        q=self.q(50,"2.60")
        snapshot=self.snapshot(0)
        costs=dict(snapshot_id=snapshot_id(snapshot),verified=True,
                   evidence_id="stock-costs",buy_order_id="buy",sell_order_id="sell",
                   observed_at=_iso(self.f.now),actual_total_cost=".20")
        s=self.state(q,0,closed_costs=costs)
        self.assertEqual(s["profile"]["phase"],"flat_after_sell")
        self.assertEqual(s["profile"]["prior_realized"],"profit")
        self.assertEqual(Decimal(s["prior_realized_net"]),Decimal(".70"))
        self.assertEqual(s["consumed_prediction_ids"],["prediction-buy","prediction-sell"])
        self.assertIsNone(self.state(q,0)["prior_realized_net"])

    def test_stock_identity_and_history_and_partial_never_assumed(self):
        q=self.q(10,"2.20")
        with self.assertRaises(ValueError):
            self.f.reader(q,self.snapshot(0),self.f.now)
        s=self.snapshot(0)
        proof=self.proof(s)
        proof["instrument"]=OTHER.instrument
        with self.assertRaises(ValueError):
            self.f.reader(q,s,self.f.now,stock_history=proof)
        self.fill("partial","BUY",20,"2.20",quantity=3,partial=True)
        q=self.q(30,"2.50")
        with self.assertRaises(ValueError):
            self.state(q,1)


class FullHoldingReviewTests(unittest.TestCase):
    def setUp(self):
        self.f=cycles.CycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.account="fixture-paper"
        self.positions=[self.position(E,3),self.position(OTHER,7)]
        self.manifest=Path(self.f.temp.name)/"holding-plans.json"
        self.manifest.write_text(json.dumps(dict(version=VERSION,mode="observation_only",plans=[
            dict(instrument=dict(category=E.category,symbol=E.symbol,security_id="listing-fixture"),
                 provider_instrument_id="1001",valid_from=_iso(T),verified_at=_iso(T),
                 verification_id="fixture-proof",size_unit="shares",session_kind="regular",
                 start=_iso(T),exit_cutoff=_iso(T+180*S),patterns=[dict(entry="DU",exit="D")],
                 costs=dict(version="fixture",quantity=3,fees=".10",slippage=".10",allocated_operating=".10"),
                 max_gap_seconds=300,window_sessions=5,min_support=1)])),encoding="utf-8")
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.manifest)

    def position(self,inst,quantity):
        return dict(account=self.account,contract_id=inst.provider_id,
                    instrument_identity=inst.instrument,quantity=quantity,available_quantity=quantity)

    def snapshot(self):
        return dict(account=self.account,equity="500",committed="0",
                    daily_realized_pnl="0",fees=".25",ownership_verified=True,
                    open_order_count=0,observed_at=_iso(self.f.now),positions=self.positions)

    def envelope(self,now):
        sid=snapshot_id(self.snapshot())
        return dict(snapshot_id=sid,account_mode=dict(account=self.account,snapshot_id=sid,
                     verified=True,evidence_id="fixture-mode",observed_at=_iso(now),mode=ExecutionMode.PAPER))

    def adapter(self):
        return VerifiedDecisionContext(account=self.account,read_snapshot=lambda _:self.snapshot(),
                    read_evidence=lambda q,now,costs:dict(self.envelope(now),trade_type="buy_hold",rule=None),
                    read_inventory_evidence=self.envelope,warren=Warren())

    def test_every_holding_visible_in_existing_service_even_without_capture_or_plan(self):
        adapter=self.adapter()
        self.f.now=T+2*S
        result=self.service.tick(candidate_context=adapter,inventory_context=adapter.inventory)
        review=result["inventory_review"]
        self.assertEqual(review["status"],"holding_review_incomplete")
        self.assertEqual({x["symbol"] for x in review["holdings"]},{"ABCD","XYZ"})
        self.assertTrue(all(r["status"]=="no_current_review" for r in review["holdings"]))
        # The existing mandatory close applies to a stock even without a
        # purchase forecast or modeled entry episode.
        self.f.capture(180,"2.50")
        self.f.now=T+182*S
        result=self.service.tick(candidate_context=adapter,inventory_context=adapter.inventory)
        review=result["inventory_review"]
        by_symbol={r["symbol"]:r for r in review["holdings"]}
        self.assertEqual(by_symbol["ABCD"]["status"],"reviewed")
        self.assertEqual(by_symbol["ABCD"]["decision"]["action"],"SELL")
        self.assertEqual(by_symbol["ABCD"]["decision"]["quantity"],3)
        self.assertEqual(by_symbol["XYZ"]["status"],"no_current_review")
        self.assertEqual(result["entry_comparison"]["inventory_review"],review)
        self.assertFalse(review["order_authorized"])

    def test_unknown_stock_listing_stays_visible_and_wrong_snapshot_never_counts(self):
        del self.positions[1]["instrument_identity"]
        self.f.now=T+2*S
        inventory=self.adapter().inventory(self.f.now)
        review=review_inventory(inventory,[],now=self.f.now)
        self.assertEqual(review["holdings"][1]["status"],"identity_unverified")
        self.assertFalse(review["all_reviewed"])
        self.f.now=T+8*S
        self.assertEqual(review_inventory(inventory,[],now=self.f.now)["status"],"inventory_unverified")

    def test_flat_account_verified_not_missing(self):
        self.positions=[]
        self.f.now=T+2*S
        adapter=self.adapter()
        review=review_inventory(adapter.inventory(self.f.now),[],now=self.f.now)
        self.assertTrue(review["all_reviewed"])
        self.assertEqual(review["status"],"reviewed")
        self.assertFalse(review_inventory(None,[],now=self.f.now)["all_reviewed"])
