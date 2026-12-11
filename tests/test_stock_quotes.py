import unittest
from midas_core.stock_quotes import normalize_stock_quote

class StockQuoteTests(unittest.TestCase):
    def setUp(self):
        self.q = dict(symbol="ABC", observation_id="q1", asset_type="stock",
                      delayed=False, timestamp="2026-12-10T14:00:00+00:00",
                      bid="1.99", ask="2.00", bid_size=100, ask_size=100)
        self.now = "2026-12-10T14:00:00.500+00:00"

    def test_valid(self):
        self.assertEqual(normalize_stock_quote(self.q, received_at=self.now)["age_seconds"], .5)

    def test_invalid(self):
        for change in (dict(delayed=True), dict(delayed=None), dict(bid="NaN"),
                       dict(ask="1"), dict(bid_size=0), dict(ask_size=True),
                       dict(timestamp="2026-12-10T13:59:58+00:00"),
                       dict(timestamp="2026-12-10T14:00:01+00:00"),
                       dict(timestamp="2026-12-10T14:00:00"), dict(observation_id="")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize_stock_quote({**self.q, **change}, received_at=self.now)
