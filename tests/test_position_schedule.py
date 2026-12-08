import unittest
from datetime import datetime, timezone, timedelta
from midas_core.orchestrator import PaperOrchestrator
from midas_core.position_schedule import schedule_position_reviews


class PositionScheduleTests(unittest.TestCase):
    def test_idempotent_five_minute_buckets(self):
        now = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)
        position = {"paper_only": True, "paper_account_id": "paper-test",
                    "contract_id": "SPY", "quantity": 1}
        with PaperOrchestrator(":memory:") as queue:
            first = schedule_position_reviews(queue, [position], now)
            self.assertEqual(first, schedule_position_reviews(queue, [position], now + timedelta(minutes=4)))
            self.assertNotEqual(first, schedule_position_reviews(queue, [position], now + timedelta(minutes=5)))
            self.assertEqual(len(queue.pending()), 1)
            self.assertEqual(queue.db.execute("SELECT status FROM events WHERE id=?", (first[0],)).fetchone(), ("superseded",))

    def test_reject_nonpaper_and_naive_time(self):
        with PaperOrchestrator(":memory:") as queue:
            with self.assertRaises(ValueError):
                schedule_position_reviews(queue, [], datetime(2026, 12, 3))
            with self.assertRaises(ValueError):
                schedule_position_reviews(queue, [{"paper_only": False}], datetime.now(timezone.utc))
            self.assertEqual(queue.pending(), [])
