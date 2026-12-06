import unittest
from datetime import datetime, timezone
from midas_core.archive_runtime import RequestBudget, ArchiveRuntime
from midas_core.market_archive import MarketArchive

class TestRuntime(unittest.TestCase):
    def test_budget(self):
        clock = [0]
        b = RequestBudget(clock=lambda:clock[0])
        self.assertTrue(all(b.acquire() for _ in range(25)))
        self.assertFalse(b.acquire())
        self.assertTrue(all(b.acquire(archive=False) for _ in range(5)))
        self.assertFalse(b.acquire(archive=False))
        clock[0]=60
        self.assertTrue(b.acquire())

    def test_tick_once_and_failure(self):
        a=MarketArchive(":memory:")
        self.addCleanup(a.close)
        class Provider:
            def read_minute(self, ts):
                raise RuntimeError("offline")
        r=ArchiveRuntime(a,Provider(),lambda t:True)
        now=datetime(2026,12,4,15,31,tzinfo=timezone.utc)
        self.assertFalse(r.tick(now)["complete"])
        self.assertIsNone(r.tick(now))
        self.assertEqual(a.gaps(["2026-12-04T15:30:00+00:00"]),["2026-12-04T15:30:00+00:00"])
