import importlib.util
import tempfile
import unittest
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
        self.assertTrue(w.assess(1000, 0, 50, -9.99).approved)
        self.assertFalse(w.assess(1000, 0, 50, -10).approved)
        self.assertTrue(w.assess(1000, 0, 50, 25).approved)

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
