import sys
import unittest
from unittest.mock import Mock, patch

from midas_core.option_quotes import quote_status, read_option_quote


class OptionQuoteTests(unittest.TestCase):
    def test_only_recent_two_sided_zero_delay_quote_passes(self):
        now = 1_700_000_000_000
        good = dict(delay_minutes=0, quote_time=now - 5_000, bid="1", ask="1.1")
        self.assertEqual(quote_status(good, now), "fresh")
        for change in (dict(delay_minutes=None), dict(delay_minutes=False), dict(delay_minutes=15),
                       dict(quote_time=now-5_001), dict(quote_time=now+1), dict(quote_time=None),
                       dict(bid=0), dict(ask="NaN"), dict(ask="Infinity"), dict(bid="2")):
            with self.subTest(change=change):
                self.assertNotEqual(quote_status({**good, **change}, now), "fresh")

    def test_snapshot_must_be_for_the_requested_contract(self):
        module = Mock()
        read = module.OptionMarketData.return_value.get_option_snapshot
        with patch.dict(sys.modules, {"webull.data.quotes.option_market_data": module}):
            for rows in ([], [{"symbol":"OTHER"}], [{"symbol":"SPY"}, {"symbol":"SPY"}]):
                read.return_value = Mock(status_code=200, json=lambda: rows)
                with self.assertRaises(ValueError):
                    read_option_quote(Mock(), "SPY270115C00600000")
