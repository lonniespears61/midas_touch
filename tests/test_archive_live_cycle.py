import unittest
from datetime import datetime
from midas_core.market_archive import MarketArchive
from midas_core.archive_live_cycle import capture_quotes, finalize_candle

class TestLiveCycle(unittest.TestCase):
    def setUp(self):
        self.a=MarketArchive(":memory:")
        self.addCleanup(self.a.close)
        self.ts="2026-12-04T15:30:00+00:00"
        self.now=datetime.fromisoformat("2026-12-04T15:30:30+00:00")
        self.closed=datetime.fromisoformat("2026-12-04T15:31:00+00:00")
        self.candle=dict(timestamp=self.ts,open=600,high=601,low=599,close=600,volume=10)
        self.quote=dict(bid=1,ask=1.1,delay_minutes=0,quote_timestamp=self.now.isoformat())
    def capture(self, contracts=("C",)):
        return capture_quotes(self.a,self.ts,contracts,True,
            lambda _:{"quotes":{"C":self.quote}},now=self.now)
    def test_complete_only_after_close(self):
        c=self.capture()
        self.assertFalse(c["complete"])
        self.assertTrue(finalize_candle(self.a,c,self.candle,now=self.closed))
    def test_missing_contract(self):
        c=self.capture(("C","P"))
        self.assertEqual(c["missing"],["P"])
        self.assertFalse(finalize_candle(self.a,c,self.candle,now=self.closed))
    def test_unclosed_candle(self):
        with self.assertRaises(ValueError):
            finalize_candle(self.a,self.capture(),self.candle,now=self.now)
    def test_past_capture_rejected(self):
        with self.assertRaises(ValueError):
            capture_quotes(self.a,self.ts,("C",),True,lambda _: {},now=self.closed)
