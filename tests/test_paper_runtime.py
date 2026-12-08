import unittest
from datetime import datetime, timezone
from unittest.mock import Mock
from midas_core.orchestrator import PaperOrchestrator
from midas_core.event_worker import Handler
from midas_core.paper_runtime import run_cycle


class RuntimeTests(unittest.TestCase):
    def test_reconciliation_blocks_processing(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = [{"resolved": False}]
        reader = Mock(return_value=[])
        with PaperOrchestrator(":memory:") as queue:
            result = run_cycle(queue, broker, reader, {}, datetime.now(timezone.utc))
            self.assertEqual(result["status"], "blocked_reconciliation")
            reader.assert_called_once()

    def test_unjournaled_open_order_blocks_runtime(self):
        broker = Mock()
        broker.reconcile_submissions.return_value = []
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("order", "broker", {})
            for count in (1, None, False, -1):
                broker.open_order_count.return_value = count
                result = run_cycle(queue, broker, lambda: [], {}, datetime.now(timezone.utc))
                self.assertEqual(result["status"], "blocked_open_orders")
                self.assertEqual(len(queue.pending()), 1)

    def test_review_is_processed(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = []
        reader = Mock(return_value=[{"paper_only": True, "paper_account_id": "paper-test",
                                    "contract_id": "SPY", "quantity": 1}])
        handler = Mock()
        with PaperOrchestrator(":memory:") as queue:
            now = datetime.now(timezone.utc)
            result = run_cycle(queue, broker, reader, {"position_review": Handler(handler)}, now)
            self.assertEqual(result["processed"], "complete")
            run_cycle(queue, broker, reader, {"position_review": Handler(handler)}, now)
            handler.assert_called_once()

    def test_interrupted_claim_blocks_cycle(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = []
        reader = Mock(return_value=[])
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("b", "broker", {})
            queue.claim_next(["broker"])
            result = run_cycle(queue, broker, reader, {}, datetime.now(timezone.utc))
            self.assertEqual(result["status"], "blocked_interrupted")
            reader.assert_called_once()

    def test_quarantined_claim_blocks_subsequent_cycle(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = []
        reader = Mock(return_value=[])
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("b", "broker", {})
            queue.claim_next(["broker"])
            queue.recover_claim("b")
            result = run_cycle(queue, broker, reader, {}, datetime.now(timezone.utc))
            self.assertEqual(result["status"], "blocked_interrupted")
            reader.assert_called_once()

    def test_drains_each_due_position_without_replaying_old_reviews_or_order(self):
        from datetime import timedelta
        from midas_core.position_schedule import schedule_position_reviews
        broker=Mock()
        broker.open_order_count.return_value=0
        broker.reconcile_submissions.return_value=[]
        now=datetime(2026,12,7,15,tzinfo=timezone.utc)
        positions=[dict(paper_only=True,paper_account_id="p",contract_id=s,quantity=1) for s in ("A","B")]
        with PaperOrchestrator(":memory:") as queue:
            schedule_position_reviews(queue,positions,now-timedelta(minutes=5))
            queue.enqueue("future","submit",{})
            seen=[]
            result=run_cycle(queue,broker,lambda:positions,{"position_review":Handler(seen.append,retry_safe=True)},now)
            self.assertEqual(result["reviews"],["complete","complete"])
            self.assertEqual({e["payload"]["contract_id"] for e in seen},{"A","B"})
            self.assertEqual([e["id"] for e in queue.pending()],["future"])

    def test_pending_order_blocks_new_processing(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = [
            {"resolved": True, "detail": {"status": "PARTIAL_FILLED"}}]
        reader = Mock(return_value=[])
        with PaperOrchestrator(":memory:") as queue:
            result = run_cycle(queue, broker, reader, {}, datetime.now(timezone.utc))
            self.assertEqual(result["status"], "blocked_open_orders")
            reader.assert_called_once()


    def test_observation_continues_during_open_order(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = [
            {"resolved": True, "detail": {"status": "PARTIAL_FILLED"}}]
        positions = [{"paper_only": True, "paper_account_id": "paper-test",
                      "contract_id": "SPY", "quantity": 1}]
        observer, handler = Mock(), Mock()
        now = datetime.now(timezone.utc)
        with PaperOrchestrator(":memory:") as queue:
            result = run_cycle(queue, broker, lambda: positions,
                               {"position_review": Handler(handler)}, now,
                               observe_positions=observer)
            self.assertEqual(result["status"], "blocked_open_orders")
            observer.assert_called_once_with(positions, now)
            handler.assert_not_called()


    def test_reconciliation_exception_blocks_orders_not_observation(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.side_effect = TimeoutError
        observer, handler = Mock(), Mock()
        now = datetime.now(timezone.utc)
        with PaperOrchestrator(":memory:") as queue:
            queue.enqueue("order", "broker", {})
            result = run_cycle(queue, broker, lambda: [],
                               {"broker": Handler(handler)}, now,
                               observe_positions=observer)
            self.assertEqual(result["status"], "blocked_reconciliation")
            observer.assert_called_once_with([], now)
            handler.assert_not_called()
            self.assertEqual(len(queue.pending()), 1)

    def test_malformed_reconciliation_detail_blocks_orders(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        broker.reconcile_submissions.return_value = [{"resolved": True, "detail": None}]
        with PaperOrchestrator(":memory:") as queue:
            result = run_cycle(queue, broker, lambda: [], {}, datetime.now(timezone.utc))
            self.assertEqual(result["status"], "blocked_open_orders")

    def test_unknown_status_is_distinct_and_blocks(self):
        broker = Mock()
        broker.open_order_count.return_value = 0
        for raw in ("CANCELED", "PARTIAL_CANCELLED", "UNRECOGNIZED"):
            broker.reconcile_submissions.return_value = [{"resolved": True, "detail": {"status": raw}}]
            with PaperOrchestrator(":memory:") as queue:
                result = run_cycle(queue, broker, lambda: [], {}, datetime.now(timezone.utc))
                self.assertEqual(result["status"], "blocked_unknown_status")
                self.assertEqual(result["raw_status"], raw)
