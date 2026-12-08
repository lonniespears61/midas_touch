import sqlite3
import tempfile
import unittest
from pathlib import Path
from midas_core.orchestrator import PaperOrchestrator


class RecoveryTests(unittest.TestCase):
    def test_quarantine_resolution_and_exclusive_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.sqlite"
            with PaperOrchestrator(path) as first, PaperOrchestrator(path) as second:
                first.enqueue("a", "submit", {})
                first.enqueue("b", "submit", {})
                event = first.claim_next(["submit"], exclusive=True)
                self.assertIsNotNone(event)
                self.assertIsNone(second.claim_next(["submit"], exclusive=True))
                first.recover_claim(event["id"])
                self.assertIsNone(second.claim_next(["submit"], exclusive=True))
                with self.assertRaises(ValueError):
                    first.resolve_reconciled(event["id"], outcome="unknown", actor="operator", evidence="none")
                first.resolve_reconciled(event["id"], outcome="confirmed_no_effect",
                                         actor="operator", evidence="synthetic broker confirmation")
                with self.assertRaises(ValueError):
                    first.resolve_reconciled(event["id"], outcome="confirmed_no_effect",
                                             actor="operator", evidence="duplicate")
                self.assertEqual(first.db.execute("SELECT count(*) FROM event_resolution_audit").fetchone()[0], 1)
                next_event = second.claim_next(["submit"], exclusive=True)
                self.assertNotEqual(next_event["id"], event["id"])

    def test_operator_excluded_during_handler_and_terminal_transitions_are_strict(self):
        from midas_core.event_worker import Handler, process_one
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"events.sqlite"
            with PaperOrchestrator(path) as queue, PaperOrchestrator(path) as operator:
                queue.enqueue("b", "broker", {})
                for transition in (lambda: queue.complete("b"), lambda: queue.fail("b","timeout")):
                    with self.assertRaises(ValueError):
                        transition()
                def ambiguous(event):
                    with self.assertRaisesRegex(RuntimeError, "busy"):
                        operator.resolve_reconciled("b", outcome="confirmed_no_effect", actor="test", evidence="fixture")
                    raise TimeoutError()
                self.assertEqual(process_one(queue, {"broker": Handler(ambiguous,retry_safe=True)}), "reconcile")
                for transition in (lambda: queue.complete("b"), lambda: queue.fail("b","timeout")):
                    with self.assertRaises(ValueError):
                        transition()
                self.assertEqual(queue.unresolved_claims()[0]["status"], "reconcile")

    def test_atomic_json_output(self):
        from midas_core.atomic_output import write_json_new
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            with self.assertRaises(ValueError):
                write_json_new(path, {"bad": float("nan")})
            self.assertFalse(path.exists())
            write_json_new(path, {"valid": 1})
            original = path.read_bytes()
            with self.assertRaises(FileExistsError):
                write_json_new(path, {"valid": 2})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(folder).iterdir()), [path])
