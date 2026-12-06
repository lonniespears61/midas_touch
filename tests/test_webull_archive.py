import unittest
from datetime import datetime, timezone
from midas_core.market_archive import MarketArchive
from midas_core.webull_archive import recover_spy_bars

class TestWebullArchive(unittest.TestCase):
    def test_bulk_and_no_fake_quotes(self):
        archive = MarketArchive(":memory:")
        self.addCleanup(archive.close)
        now = datetime(2026,12,5,tzinfo=timezone.utc)
        minutes = ["2026-12-04T15:30:00+00:00","2026-12-04T15:31:00+00:00"]
        calls = []
        def fetch():
            calls.append(1)
            return [dict(timestamp=t,open=600,high=601,low=599,close=600,volume=100) for t in minutes]
        report = recover_spy_bars(archive,fetch,minutes,now=now)
        self.assertEqual(report,dict(requests=1,recovered=2,missing=[]))
        self.assertEqual(archive.gaps(minutes),minutes)
        self.assertEqual(recover_spy_bars(archive,fetch,minutes,now=now)["requests"],0)
        self.assertEqual(len(calls),1)
        self.assertEqual(archive.db.execute("SELECT COUNT(*) FROM quotes").fetchone()[0],0)
