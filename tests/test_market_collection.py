import unittest
from datetime import datetime, timezone
from midas_core.market_archive import MarketArchive
from midas_core.market_collection import MinuteSnapshot, collect, recover, read_for_ben

class Provider:
    def read_minute(self, ts):
        return MinuteSnapshot(ts, dict(open=600,high=601,low=599,close=600,volume=100),
                              {"C":dict(bid=1,ask=1.1,quote_timestamp=ts)}, ("C",), True)

class TestCollection(unittest.TestCase):
    def setUp(self):
        self.archive = MarketArchive(":memory:")
        self.now = datetime(2026,12,5,20,tzinfo=timezone.utc)
        self.minutes = ["2026-12-04T15:30:00+00:00","2026-12-04T15:31:00+00:00"]

    def tearDown(self):
        self.archive.close()

    def test_bounded_recovery_and_ben(self):
        report = recover(self.archive, Provider(), self.minutes, now=self.now,max_minutes=1)
        self.assertEqual(report["remaining"],self.minutes[1:])
        rows, excluded = read_for_ben(self.archive,self.minutes,now=self.now)
        self.assertEqual(len(rows),1)
        self.assertEqual(excluded,self.minutes[1:])
        self.assertEqual(recover(self.archive,Provider(),self.minutes,now=self.now)["remaining"],[])

    def test_provider_failure(self):
        class Broken:
            def read_minute(self, ts):
                raise RuntimeError("offline")
        report = recover(self.archive,Broken(),self.minutes,now=self.now)
        self.assertEqual(report["remaining"],self.minutes)
        self.assertEqual(len(report["failures"]),2)

    def test_mismatched_timestamp(self):
        class Wrong:
            def read_minute(self, ts):
                return Provider().read_minute("2026-12-04T15:32:00+00:00")
        with self.assertRaises(ValueError):
            collect(self.archive,Wrong(),self.minutes[0],now=self.now)
