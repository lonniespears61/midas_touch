import tempfile
import unittest
from pathlib import Path
from midas_core.orchestrator import PaperOrchestrator


class EventClaimTests(unittest.TestCase):
    def test_exclusive_claim_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.sqlite"
            with PaperOrchestrator(path) as first, PaperOrchestrator(path) as second:
                first.enqueue("order", "broker", {"paper_only": True})
                first.enqueue("analysis", "analysis", {})
                self.assertEqual(first.claim_next(["broker"])["id"], "order")
                self.assertIsNone(second.claim_next(["broker"]))
                self.assertEqual(second.claim_next(["analysis"])["id"], "analysis")
                second.complete("analysis")
            with PaperOrchestrator(path) as restarted:
                self.assertEqual([e["id"] for e in restarted.interrupted()], ["order"])
                self.assertIsNone(restarted.claim_next(["broker"]))
                restarted.recover_claim("order")
                self.assertIsNone(restarted.claim_next(["broker"]))
                self.assertEqual(restarted.interrupted(), [])

    def test_reconciled_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            with PaperOrchestrator(Path(folder) / "events.sqlite") as queue:
                queue.enqueue("order", "broker", {})
                queue.claim_next(["broker"])
                queue.recover_claim("order")
                queue.resolve_reconciled("order", outcome="confirmed_complete", actor="test", evidence="fixture")
                self.assertEqual(queue.pending(), [])
                self.assertEqual(queue.interrupted(), [])
                with self.assertRaises(ValueError):
                    queue.recover_claim("order")
