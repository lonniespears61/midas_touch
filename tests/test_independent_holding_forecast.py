"""Independent holding research and Joe decisions without purchase lineage."""
from decimal import Decimal
import json
import unittest

from midas_core.pattern_profit_learning import HoldingCandidate
from midas_core.pattern_learning_service import load_plans,VERSION
from midas_core.prospective_outcome_ledger import _iso
import test_pattern_learning_cycle as fixtures

T,S,E=fixtures.T,fixtures.S,fixtures.E


class IndependentHoldingTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.CycleTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.candidate=HoldingCandidate("","D",".50")
        self.f.cycle=self.f.make_cycle(patterns=[self.candidate])

    def train(self,terminal):
        # Discover a current U condition rather than entering on every
        # quote. The terminal D must not start another comparison.
        self.f.ledger.db.execute("DELETE FROM pattern_cycle_streams")
        self.f.ledger.db.commit()
        self.candidate=HoldingCandidate("U","D",".50")
        self.f.cycle=self.f.make_cycle(patterns=[self.candidate])
        self.f.capture(0,"2.10")
        self.f.capture(60,"2.20")
        first=self.f.tick(62)
        self.assertEqual(first["forecast_statuses"]["holding_issued"],1)
        ident=self.f.episodes()[0]
        self.f.capture(120,"2.50")
        self.f.tick(122)
        self.f.capture(180,terminal)
        self.f.tick(182)
        report=self.f.cycle.book.report(ident)
        self.assertEqual(report["status"],"resolved")
        self.assertEqual(report["episode"]["terminal"]["net_basis"],"incremental_vs_initial_sell_now")
        initial=next(x for x in report["forecasts"] if x["forecast"]["profile"]["exit_progress"]=="")
        later=next(x for x in report["forecasts"] if x["forecast"]["profile"]["exit_progress"]=="U")
        self.assertEqual(initial["forecast"]["profile"]["stage"],"hold")
        self.assertEqual(initial["forecast"]["profile"]["holding_basis"],"sell_now")
        self.assertEqual(Decimal(initial["grade"]["incremental_net"]),
                         (Decimal(terminal)-Decimal("2.20"))*100-Decimal(".50"))
        self.assertEqual(Decimal(later["grade"]["incremental_net"]),
                         (Decimal(terminal)-Decimal("2.50"))*100-Decimal(".50"))
        self.assertEqual(later["grade"]["net"],later["grade"]["incremental_net"])
        self.assertEqual(later["grade"]["holding_seconds"],60)
        self.assertFalse(initial["grade"]["actual_fills"])
        return initial["forecast"]["profile"]

    def decide(self,profile,*,missing_proof=False):
        self.f.capture(240,"2.60")
        def context(q,now):
            rule=dict(rule_id="fixture-hold",evidence_id="fixture-development",
                      trade_type="buy_hold",instrument=E.instrument,provenance="synthetic",
                      frozen_at=_iso(T+185*S),profile=profile)
            pos=dict(paper_only=True,provenance="synthetic",instrument=E.instrument,
                     review_id="fixture-existing-holding",coverage_verified=True,
                     observed_at=_iso(now),quantity=100,available_quantity=100,
                     hold_profile=profile)
            if not missing_proof:
                pos["hold_profile_evidence_id"]="fixture-matched-holding"
            # Explicit unknown acquisition history, not a simulated BUY.
            return dict(trade_type="buy_hold",rule=rule,position=pos,trade_state=None)
        result=self.f.tick(242,decision_context=context)
        return result["decisions"][0]["decision"]

    def test_existing_stock_positive_increment_recommends_hold(self):
        profile=self.train("2.40")
        d=self.decide(profile)
        self.assertEqual(d["action"],"HOLD")
        self.assertEqual(Decimal(d["expected_incremental_net"]),Decimal("19.50"))
        self.assertEqual(Decimal(d["probability_holding_better"]),1)
        self.assertIsNone(d["expected_net"])
        self.assertIsNone(d["probability_net_profit"])
        self.assertEqual(d["net_basis"],"incremental_vs_sell_now")
        self.assertFalse(d["order_authorized"])

    def test_existing_stock_negative_increment_recommends_sell(self):
        profile=self.train("2.10")
        d=self.decide(profile)
        self.assertEqual(d["action"],"SELL")
        self.assertEqual(Decimal(d["expected_incremental_net"]),Decimal("-10.50"))
        self.assertEqual(Decimal(d["probability_holding_better"]),0)
        self.assertFalse(d["order_authorized"])

    def test_no_holding_scope_proof_no_recommendation(self):
        d=self.decide(self.train("2.40"),missing_proof=True)
        self.assertEqual(d["action"],"NO TRADE")
        self.assertTrue(d["review_required"])

    def test_bid_size_matters_not_purchase_ask_size(self):
        self.f.capture(0,"2.20",ask_size=1,bid_size=100)
        self.assertEqual(self.f.tick(2)["forecast_statuses"]["holding_issued"],1)
        self.f.capture(60,"2.10",bid_size=99)
        self.f.tick(62)
        report=self.f.cycle.book.report(self.f.episodes()[0])
        self.assertEqual(report["status"],"unresolved")
        self.assertEqual(report["episode"]["terminal"]["reason"],"insufficient_exit_size")

    def test_manifest_explicit_independent_holding_hypothesis(self):
        from pathlib import Path
        path=Path(self.f.temp.name)/"hold.json"
        plan=dict(instrument=dict(category=E.category,symbol=E.symbol,security_id=E.security_id),
                  provider_instrument_id="1001",valid_from=_iso(T),verified_at=_iso(T),
                  verification_id="fixture-proof",size_unit="shares",session_kind="regular",
                  start=_iso(T),exit_cutoff=_iso(T+3600*S),
                  patterns=[dict(hold_condition="",exit="D",incremental_cost=".50")],
                  costs=dict(version="fixture",quantity=100,fees="1",slippage=".5",allocated_operating=".5"),
                  max_gap_seconds=300,window_sessions=5,min_support=1)
        path.write_text(json.dumps(dict(version=VERSION,mode="observation_only",plans=[plan])),
                        encoding="utf-8")
        _,kw,_=next(iter(load_plans(path).values()))
        self.assertEqual(kw["patterns"],(self.candidate,))
