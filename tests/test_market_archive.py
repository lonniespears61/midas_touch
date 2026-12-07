import unittest
from datetime import datetime, timezone
from midas_core.market_archive import MarketArchive, cutoff

class TestMarketArchive(unittest.TestCase):
    def setUp(self):
        self.archive = MarketArchive(":memory:")
        self.now = datetime(2026,12,5,20,tzinfo=timezone.utc)
        self.ts = "2026-12-04T15:30:00+00:00"
        self.candle = dict(open=600,high=601,low=599,close=600,volume=100)
        self.quote = dict(bid=1,ask=1.1,quote_timestamp=self.ts)

    def tearDown(self):
        self.archive.close()

    def test_recovery_and_deduplication(self):
        a = self.archive
        self.assertFalse(a.record(self.ts,self.candle,{},["C"],universe_verified=True,now=self.now))
        self.assertEqual(a.gaps([self.ts]),[self.ts])
        for _ in range(2):
            self.assertTrue(a.record(self.ts,None,{"C":self.quote},["C"],universe_verified=True,now=self.now))
        self.assertEqual(a.gaps([self.ts]),[])
        self.assertEqual(a.db.execute("SELECT COUNT(*) FROM quotes").fetchone()[0],1)

    def test_unverified_universe(self):
        self.assertFalse(self.archive.record(self.ts,self.candle,{"C":self.quote},["C"],now=self.now))

    def test_missing_bid_ask(self):
        self.assertFalse(self.archive.record(self.ts,self.candle,{"C":{"last":1}},["C"],universe_verified=True,now=self.now))

    def test_retention(self):
        self.archive.record(self.ts,self.candle,{"C":self.quote},["C"],universe_verified=True,now=self.now)
        self.archive.prune(datetime(2027,6,5,tzinfo=timezone.utc))
        for table in ("candles","quotes","coverage"):
            self.assertEqual(self.archive.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],0)

    def test_calendar_month_clamp(self):
        self.assertEqual(cutoff(datetime(2026,8,31,tzinfo=timezone.utc)),"2026-02-28T00:00:00+00:00")

    def test_reject_old_data(self):
        with self.assertRaises(ValueError):
            self.archive.record("2026-01-01T15:30:00+00:00",self.candle,{},[],now=self.now)
