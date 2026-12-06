import unittest
from midas_core.archive_provider import ArchiveProvider
from midas_core.archive_quote_validation import eligible_quote

class TestArchiveProvider(unittest.TestCase):
    def setUp(self):
        self.ts="2026-12-04T15:30:00+00:00"
        self.quote=dict(bid="1",ask="1.1",delay_minutes=0,
                        quote_timestamp="2026-12-04T15:30:59+00:00")
    def test_valid(self):
        self.assertTrue(eligible_quote(self.quote,self.ts))
    def test_wrong_minute(self):
        self.assertFalse(eligible_quote(dict(self.quote,quote_timestamp="2026-12-04T15:31:00+00:00"),self.ts))
    def test_delay(self):
        for delay in (None,15,False):
            self.assertFalse(eligible_quote(dict(self.quote,delay_minutes=delay),self.ts))
    def test_provider(self):
        provider=ArchiveProvider(lambda:[dict(timestamp=self.ts,open=600,high=601,low=599,close=600,volume=10)],
            lambda ts:(["C","P"],False),
            lambda symbols:{"quotes":{"C":self.quote,"P":dict(self.quote,delay_minutes=15)}})
        result=provider.read_minute(self.ts)
        self.assertEqual(set(result.quotes),{"C"})
        self.assertEqual(result.expected_contracts,("C","P"))
        self.assertFalse(result.universe_verified)
