"""Exact-size alternatives through the existing capture, learner and Joe."""
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import unittest

from agents.agent_03_warren.risk import Warren
from midas_core.execution_mode import ExecutionMode
from midas_core.pattern_learning_service import PatternLearningService,load_plans,VERSION
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import CostEstimate
from midas_core.verified_decision_context import VerifiedDecisionContext
from midas_core.webull_account_snapshot import snapshot_id
import test_pattern_learning_cycle as fixtures
from test_pattern_learning_cycle import T,S,E,P


class MultiQuantityForecastTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.CycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.manifest=Path(self.f.temp.name)/"quantities.json"
        self.costs=[CostEstimate("fixture",n,".10",".10",".10") for n in (2,4,5)]
        def record(c):
            return {k:v for k,v in c.record().items() if k!="estimated_total"}
        self.plan=dict(instrument=dict(category=E.category,symbol=E.symbol,security_id="listing-fixture"),
                       provider_instrument_id="1001",valid_from=_iso(T),verified_at=_iso(T),
                       verification_id="fixture-proof",size_unit="shares",session_kind="regular",
                       start=_iso(T),exit_cutoff=_iso(T+3600*S),patterns=[dict(entry="DU",exit="D")],
                       costs=record(self.costs[0]),quantity_costs=[record(c) for c in self.costs[1:]],
                       max_gap_seconds=300,window_sessions=5,min_support=1)
        self.write()
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.manifest)

    def write(self):
        self.manifest.write_text(json.dumps(dict(version=VERSION,mode="observation_only",
                                                plans=[self.plan])),encoding="utf-8")

    def tick(self,sec,**kw):
        self.f.now=T+sec*S
        return self.service.tick(**kw)

    def reports(self):
        cycle=next(iter(self.service.cycles.values()))
        return [cycle.book.report(i) for i in self.f.episodes()]

    def test_independent_exact_quantity_samples_drive_existing_joe_selector(self):
        self.f.entry()
        r=self.tick(122)
        self.assertEqual(r["streams"][0]["processed"],3)
        self.assertEqual(r["streams"][0]["forecast_statuses"]["issued"],3)
        self.assertEqual(len(self.f.episodes()),3)
        self.f.capture(181,"2.60")
        self.tick(183)
        self.f.capture(242,"2.50")
        self.tick(244)
        profiles={}
        for report in self.reports():
            self.assertEqual(report["status"],"resolved")
            f=next(x["forecast"] for x in report["forecasts"]
                   if x["forecast"]["profile"]["stage"]=="entry")
            profiles[f["profile"]["costs"]["quantity"]]=f["profile"]
        self.assertEqual(set(profiles),{2,4,5})
        account="fixture-paper"
        def snapshot():
            return dict(account=account,equity="500",committed="0",daily_realized_pnl="0",
                        fees=".25",positions=[],ownership_verified=True,open_order_count=0,
                        observed_at=_iso(self.f.now))
        def evidence(q,now,costs):
            sid=snapshot_id(snapshot())
            def proof(**extra):
                return dict(account=account,snapshot_id=sid,verified=True,
                            evidence_id="fixture-proof",observed_at=_iso(now),**extra)
            rule=dict(rule_id="fixture-rule-"+str(costs.quantity),evidence_id="fixture-development",
                      trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                      frozen_at=_iso(T+244*S),profile=profiles[costs.quantity])
            return dict(trade_type="buy_hold",snapshot_id=sid,rule=rule,
                        account_mode=proof(mode=ExecutionMode.PAPER),
                        funds=proof(currency="USD",available_funds="100"))
        adapter=VerifiedDecisionContext(account=account,read_snapshot=lambda _:snapshot(),
                    read_evidence=evidence,warren=Warren())
        self.f.entry(300)
        result=self.tick(422,candidate_context=adapter)
        comparison=result["entry_comparison"]
        self.assertEqual(comparison["status"],"next_entry_selected")
        self.assertEqual(comparison["selected"]["quantity"],4)
        self.assertEqual(Decimal(comparison["selected"]["expected_net"]),Decimal(".86"))
        self.assertEqual(result["streams"][0]["forecast_statuses"]["issued"],3)
        self.assertNotIn("decisions",result["streams"][0])
        self.assertTrue(all(x["candidate_only"] for x in result["streams"][0]["candidate_reviews"]))
        self.assertFalse(comparison["order_authorized"])
        self.assertFalse(comparison["selected"]["order_authorized"])
        for report in self.reports():
            if report["status"]!="open":
                continue
            f=next(x["forecast"] for x in report["forecasts"] if x["forecast"]["profile"]["stage"]=="entry")
            self.assertEqual(f["estimate"]["resolved"],1)
        rejected=next(r for r in comparison["candidates"] if r["quantity"]==5)
        self.assertEqual(rejected["evaluation"]["context_evidence"]["risk_screen_reason"],
                         "projected_daily_loss_limit_exceeded")
        self.assertEqual(self.f.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],8)
        saved=json.loads(self.f.ledger.db.execute("SELECT payload FROM pattern_entry_batches").fetchone()[0])
        self.assertEqual(saved,comparison)
        self.service=PatternLearningService(self.f.ledger,self.f.source,self.manifest)
        self.assertIsNone(self.tick(423,candidate_context=adapter)["entry_comparison"])
        self.assertEqual(len(self.f.episodes()),6)

    def test_quantity_without_displayed_liquidity_does_not_inherit_smaller_sample(self):
        self.f.capture(0,"2.20")
        self.f.capture(61,"2.10")
        self.f.capture(120,"2.20",bid_size=4,ask_size=4)
        r=self.tick(122)
        self.assertEqual(r["streams"][0]["forecast_statuses"]["issued"],2)
        self.assertEqual(r["streams"][0]["forecast_statuses"]["insufficient_entry_size"],1)
        self.assertEqual({x["episode"]["costs"]["quantity"] for x in self.reports()},{2,4})
        self.assertEqual(self.f.ledger.db.execute("SELECT count(*) FROM pattern_cycle_dispositions").fetchone()[0],3)

    def test_duplicate_quantity_manifest_and_single_context_rejected(self):
        self.plan["quantity_costs"].append(dict(self.plan["costs"]))
        self.write()
        with self.assertRaises(ValueError):
            load_plans(self.manifest)
        self.plan["quantity_costs"].pop()
        self.write()
        with self.assertRaises(ValueError):
            self.tick(2,decision_context=lambda *_:None)

    def test_same_exact_size_cannot_be_recounted_using_alternative_flag(self):
        self.f.entry()
        self.tick(122)
        cycle=next(iter(self.service.cycles.values()))
        report=next(r for r in self.reports() if r["episode"]["costs"]["quantity"]==2)
        history=[cycle._restore(q) for q in report["episode"]["entry_history"]]
        r=cycle.book.issue(history,P,costs=self.costs[0],max_gap=cycle.max_gap,
                exit_cutoff=cycle.exit_cutoff,window_sessions=cycle.window,min_support=cycle.minimum,
                quantity_alternative=True)
        self.assertEqual(r["status"],"already_recorded")
        self.assertEqual(len(self.f.episodes()),3)

    def test_consumed_entry_blocks_all_sibling_quantities(self):
        from midas_core.confirmed_trade_state import VERSION as STATE_VERSION
        self.f.entry()
        self.tick(122)
        cycle=next(iter(self.service.cycles.values()))
        reports=self.reports()
        report=next(r for r in reports if r["episode"]["costs"]["quantity"]==2)
        entry=report["forecasts"][0]["forecast"]
        q=cycle._restore(entry["reference"])
        state=dict(version=STATE_VERSION,profile=dict(version=STATE_VERSION,
                    phase="flat_after_sell",prior_realized="profit"),
                    actual_fill_evidence=True,order_authorized=False,
                    instrument=E.instrument,reference_id=q.evidence_id,
                    observed_at=_iso(self.f.now),quantity=0,
                    consumed_prediction_ids=[entry["forecast_id"]])
        history=[cycle._restore(v) for v in report["episode"]["entry_history"]]
        for costs in self.costs:
            result=cycle.book.issue(history,P,costs=costs,max_gap=cycle.max_gap,
                      exit_cutoff=cycle.exit_cutoff,window_sessions=cycle.window,
                      min_support=cycle.minimum,trade_state=state,reevaluate=True,
                      quantity_alternative=costs!=cycle.costs)
            self.assertEqual(result["status"],"entry_trigger_already_consumed")
        self.assertEqual(len(self.f.episodes()),3)
