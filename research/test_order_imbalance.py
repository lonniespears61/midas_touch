from dataclasses import replace
import unittest

from research.order_imbalance import Quote, assess, imbalance


class ImbalanceTests(unittest.TestCase):
    def setUp(self):
        self.q = Quote("SPY", "US_ETF", "test-feed", "600.00", "600.01",
                       300, 100, "shares", 100000, 100200, 0, "quote_event")

    def test_ratio(self):
        self.assertEqual(imbalance(300, 100), .5)
        self.assertEqual(imbalance(100, 300), -.5)
        self.assertEqual(imbalance(100, 100), 0.)
        self.assertAlmostEqual(imbalance(200, 100), 1/3)
        self.assertLess(abs(imbalance(1, 1000)), 1)

    def test_valid_preserves_provenance(self):
        a = assess(self.q, 100300)
        self.assertTrue(a.accepted)
        self.assertEqual(a.imbalance, .5)
        self.assertEqual(a.quote, self.q)
        self.assertEqual(a.age_ms, 300)
        self.assertEqual(a.decision_ms, 100300)

    def test_missing_or_delayed(self):
        for delay, reason in [(None, "unknown_delay"), (False, "unknown_delay"),
                              (-1, "unknown_delay"), (15, "delayed")]:
            with self.subTest(delay=delay):
                a = assess(replace(self.q, delay_minutes=delay), 100300)
                self.assertEqual(a.status, reason)
                self.assertIsNone(a.imbalance)

    def test_freshness_at_decision_not_receipt(self):
        self.assertTrue(assess(self.q, 105000).accepted)
        a = assess(self.q, 105001)
        self.assertEqual(a.status, "stale")
        self.assertIsNone(a.imbalance)

    def test_time_order_and_last_trade(self):
        self.assertEqual(assess(self.q, 100199).status, "invalid_time_order")
        self.assertEqual(assess(replace(self.q, quote_timestamp_ms=100201), 100300).status,
                         "invalid_time_order")
        self.assertEqual(assess(replace(self.q, quote_timestamp_ms=None), 100300).status,
                         "invalid_timestamp")
        self.assertEqual(assess(replace(self.q, timestamp_kind="last_trade"), 100300).status,
                         "unknown_quote_timestamp")

    def test_price_validation(self):
        for price in (None, "NaN", "Infinity", "0", "-1", "601", True):
            with self.subTest(price=price):
                self.assertEqual(assess(replace(self.q, bid=price), 100300).status,
                                 "invalid_or_crossed_prices")
        self.assertTrue(assess(replace(self.q, ask=self.q.bid), 100300).accepted)

    def test_size_validation(self):
        for size in (None, True, 0, -1, 1.5, "100"):
            with self.subTest(size=size):
                self.assertEqual(assess(replace(self.q, ask_size=size), 100300).status,
                                 "invalid_sizes")
        self.assertEqual(assess(replace(self.q, size_unit="lots"), 100300).status,
                         "unknown_size_unit")

    def test_instrument_and_feed(self):
        self.assertEqual(assess(replace(self.q, symbol="QQQ"), 100300).status,
                         "instrument_mismatch")
        self.assertEqual(assess(replace(self.q, asset_class="US_OPTION"), 100300).status,
                         "instrument_mismatch")
        self.assertEqual(assess(replace(self.q, feed=""), 100300).status, "unknown_feed")


if __name__ == "__main__":
    unittest.main()
