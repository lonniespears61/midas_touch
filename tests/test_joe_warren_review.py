import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.execution_mode import ExecutionMode
from midas_core.joe_observation_bridge import KIND as PROPOSAL_KIND
from midas_core.joe_warren_review import KIND, review
from midas_core.launch_ledger import initialize, save, read


class JoeWarrenTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = sqlite3.connect(Path(tmp.name)/"launch.sqlite")
        self.addCleanup(self.db.close)
        self.suspension = AnomalySuspension(Path(tmp.name)/"risk.sqlite")
        self.now = datetime(2026,12,14,15,0,2,tzinfo=timezone.utc)
        self.day = "2026-12-14"
        self.contract = "SPY261214C00600000"
        initialize(self.db,self.now)
        self.snapshot = dict(account="fixture", observed_at=self.now.isoformat(),
            equity="1000", committed="0", daily_realized_pnl="0", fees=".25",
            ownership_verified=True, open_order_count=0, positions=[],
            capital_evidence=dict(authorized="100",uncommitted="100",buying_power="90",
                held_risk="0",pending_risk="0",coverage_verified=True))
        self.quote = dict(symbol=self.contract, quote_time=int(self.now.timestamp()*1000),
            received_at=self.now.isoformat(),delay_minutes=0,bid=".04",ask=".05",
            bid_size=1,ask_size=1)

    def persist(self, *, action="enter", price=".05", covered=True):
        save(self.db,PROPOSAL_KIND,self.now,dict(provenance="synthetic",
             order_authorized=False, position_coverage_verified=covered,
             proposal=dict(provenance="synthetic",research_only=True,order_authorized=False,
                 decision=dict(id="d",timestamp=self.now.isoformat(),action=action,paper_only=True),
                 contract_id=self.contract,quantity=1,reference_limit_price=price)))

    def run_review(self, **overrides):
        args = dict(now=self.now,suspension=self.suspension,
            read_snapshot=lambda:self.snapshot,read_verified_account_mode=lambda _:ExecutionMode.PAPER,
            read_quote=lambda _:self.quote,owned_quantity=lambda _:1,stopped=lambda:False,
            provenance="synthetic")
        args.update(overrides)
        return review(self.db,"d",**args)

    def test_approved_is_diagnostic_only_and_persisted(self):
        self.persist()
        r=self.run_review()
        self.assertTrue(r["risk_approved"])
        self.assertFalse(r["order_authorized"])
        self.assertTrue(r["research_only"])
        self.assertEqual(read(self.db,self.day,KIND),[r])
        self.assertNotIn("fixture",str(r))
        self.assertNotIn("order",r)

    def test_daily_projected_loss(self):
        self.persist()
        self.snapshot["daily_realized_pnl"]="-5"
        r=self.run_review()
        self.assertFalse(r["risk_approved"])
        self.assertEqual(r["reason"],"projected_daily_loss_limit_exceeded")

    def test_profit_target_not_ceiling(self):
        self.persist()
        self.snapshot["daily_realized_pnl"]="10"
        self.assertTrue(self.run_review()["risk_approved"])

    def test_capital_gate(self):
        self.persist()
        self.snapshot["capital_evidence"]["authorized"]="20"
        self.snapshot["capital_evidence"]["uncommitted"]="20"
        r=self.run_review()
        self.assertFalse(r["risk_approved"])
        self.assertEqual(r["reason"],"authorized_trade_limit")

    def test_persistent_anomaly_blocks_entry(self):
        self.persist()
        self.suspension.record("anomaly",self.now)
        r=self.run_review()
        self.assertFalse(r["risk_approved"])
        self.assertEqual(r["reason"],"anomaly_research_suspension")

    def test_covered_exit_review_during_anomaly(self):
        self.persist(action="exit",price=".04")
        self.snapshot["positions"]=[dict(account="fixture",contract_id=self.contract,
            quantity=1,available_quantity=1)]
        self.suspension.record("anomaly",self.now)
        r=self.run_review()
        self.assertTrue(r["risk_approved"])
        self.assertFalse(r["order_authorized"])
        self.assertEqual(r["reason"],"covered_close")

    def test_stale_snapshot_denied(self):
        self.persist()
        self.snapshot["observed_at"]=(self.now-timedelta(seconds=6)).isoformat()
        self.assertFalse(self.run_review()["risk_approved"])

    def test_wrong_mode_denied(self):
        self.persist()
        self.assertFalse(self.run_review(read_verified_account_mode=lambda _:ExecutionMode.LIVE)["risk_approved"])

    def test_changed_quote_denied(self):
        self.persist()
        self.quote["ask"]=".06"
        self.assertEqual(self.run_review()["reason"],"quote_changed_or_unverified")

    def test_stop_denied(self):
        self.persist()
        self.assertEqual(self.run_review(stopped=lambda:True)["reason"],"operation_stopped_or_unverified")

    def test_hold_is_not_order(self):
        self.persist(action="hold")
        self.assertEqual(self.run_review()["reason"],"not_an_order_proposal")

    def test_exit_requires_owned_quantity(self):
        self.persist(action="exit",price=".04")
        self.snapshot["positions"]=[dict(account="fixture",contract_id=self.contract,
            quantity=1,available_quantity=1)]
        self.assertEqual(self.run_review(owned_quantity=lambda _:0)["reason"],"position_ownership_unverified")


if __name__=="__main__":
    unittest.main()
