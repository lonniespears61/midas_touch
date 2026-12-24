import importlib.util
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime
from pathlib import Path
from midas_core.anomaly_suspension import AnomalySuspension

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    import sys
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

Warren = load("warren_anomaly_risk", "agents/agent_03_warren/risk.py").Warren
joe = load("joe_anomaly_test", "agents/05-trader-joe/joe.py")

def at(day):
    return datetime.fromisoformat(day + "T15:00:00+00:00")

class WarrenAnomalyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / "state.sqlite")
        self.ledger = AnomalySuspension(self.path)

    def test_loss_limit_and_profit_not_ceiling(self):
        w = Warren()
        self.assertFalse(w.assess(1000, 0, 50, -9.99).approved)
        self.assertTrue(w.assess(1000, 0, 2, -8).approved)
        self.assertFalse(w.assess(1000, 0, 50, -10).approved)
        self.assertTrue(w.assess(1000, 0, 35, 25).approved)
        self.assertFalse(w.assess(1000, 0, 50, 25).approved)

    def test_connections_closed_on_success_duplicate_and_failed_release(self):
        opened = []
        connect = sqlite3.connect

        def track(path):
            opened.append(connect(path))
            return opened[-1]

        now = at("2026-12-11")
        with patch("midas_core.anomaly_suspension.sqlite3.connect", side_effect=track):
            ledger = AnomalySuspension(self.path, verify_owner=lambda *args: True)
            ledger.record("a", now)
            ledger.record("a", now)
            with self.assertRaises(ValueError):
                ledger.authorize("other", now, authorization="test")
            self.assertIsNotNone(ledger.entry_block_reason(now))
            ledger.authorize("a", now, authorization="test")
            self.assertIsNone(ledger.entry_block_reason(now))
        self.assertTrue(opened)
        for db in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")

    def test_persistence_duplicate_and_weekend(self):
        self.ledger.record("a", at("2026-12-11"))
        self.ledger.record("a", at("2026-12-11"))
        reopened = AnomalySuspension(self.path)
        self.assertIsNotNone(reopened.entry_block_reason(at("2026-12-14")))
        self.assertIsNone(reopened.entry_block_reason(at("2026-12-15")))
        reopened.record("b", at("2026-12-15"))
        self.assertIsNotNone(reopened.entry_block_reason(at("2026-12-17")))
        self.assertIsNone(reopened.entry_block_reason(at("2026-12-18")))

    def test_manual_hold_and_authenticated_reset(self):
        for i in range(4):
            self.ledger.record(str(i), at("2026-12-11"))
        self.assertEqual(self.ledger.entry_block_reason(at("2026-12-23")), "manual_anomaly_authorization_required")
        with self.assertRaises(PermissionError):
            self.ledger.authorize("3", at("2026-12-23"), authorization="approval")
        verified = AnomalySuspension(self.path, verify_owner=lambda event, auth: event == "3" and auth == "approval")
        verified.authorize("3", at("2026-12-23"), authorization="approval")
        self.assertIsNone(verified.entry_block_reason(at("2026-12-23")))
        with self.assertRaises(ValueError):
            verified.authorize("3", at("2026-12-23"), authorization="approval")
        verified.record("new", at("2026-12-28"))
        self.assertIsNotNone(verified.entry_block_reason(at("2026-12-29")))
        self.assertIsNone(verified.entry_block_reason(at("2026-12-30")))

    def test_joe_blocks_entry_before_order_fingerprint(self):
        self.ledger.record("a", at("2026-12-11"))
        decision = {"id":"joe1", "action":"enter", "paper_only":True,
                    "timestamp":at("2026-12-14").isoformat()}
        with self.assertRaisesRegex(ValueError, "anomaly_research_suspension"):
            joe.create_order_intent({"side":"buy_to_open"}, decision, suspension=self.ledger)

    def test_covered_exit_during_manual_hold(self):
        for i in range(4):
            self.ledger.record(str(i), at("2026-12-11"))
        timestamp = at("2026-12-23").isoformat()
        evidence = {"review_id":"review1", "paper_account_id":"paper1",
                    "contract_id":"contract1", "available_quantity":2, "paper_only":True}
        decision = joe.record_decision("joe-exit", timestamp, "exit", "reduce risk",
                                       "test", position_review_id="review1", position_evidence=evidence)
        order = {"order_id":"exit1", "contract_id":"contract1", "paper_account_id":"paper1",
                 "side":"sell_to_close", "quantity":2, "order_type":"limit", "time_in_force":"day"}
        intent = joe.create_order_intent(order, decision, suspension=self.ledger)
        warren = Warren(suspension=self.ledger)
        result = warren.record("risk1", timestamp, decision["id"], intent,
                               1000, 100, 0, daily_realized_pnl=-10, held_quantity=2)
        self.assertTrue(result["approved"])
        self.assertEqual(result["reason"], "covered_close")
        with self.assertRaises(ValueError):
            joe.create_order_intent({**order, "quantity":3}, decision, suspension=self.ledger)
        invalid = warren.record("risk2", timestamp, decision["id"], {**intent, "quantity":3},
                                1000, 100, 0, held_quantity=2)
        self.assertFalse(invalid["approved"])
        self.assertEqual(self.ledger.entry_block_reason(at("2026-12-23")),
                         "manual_anomaly_authorization_required")
