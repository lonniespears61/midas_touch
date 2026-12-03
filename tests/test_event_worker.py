import unittest
from midas_core.orchestrator import PaperOrchestrator
from midas_core.event_worker import Handler, process_one


class WorkerTests(unittest.TestCase):
    def test_success(self):
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("a", "analysis", {})
            seen = []
            self.assertEqual(process_one(queue, {"analysis": Handler(seen.append)}), "complete")
            self.assertEqual(seen[0]["id"], "a")
            self.assertIsNone(process_one(queue, {"analysis": Handler(seen.append)}))

    def test_uncertain_operation_is_not_retried(self):
        def fail(event):
            raise TimeoutError()
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("b", "broker", {})
            handlers = {"broker": Handler(fail)}
            self.assertEqual(process_one(queue, handlers), "reconcile")
            self.assertIsNone(process_one(queue, handlers))

    def test_retry_safe_analysis_is_bounded(self):
        def fail(event):
            raise ValueError()
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("a", "analysis", {})
            handlers = {"analysis": Handler(fail, retry_safe=True)}
            for _ in range(3):
                self.assertEqual(process_one(queue, handlers), "retry_or_failed")
            self.assertIsNone(process_one(queue, handlers))
