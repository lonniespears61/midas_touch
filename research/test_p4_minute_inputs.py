import csv
import io
import unittest
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from p4_minute_inputs import NY, MINUTE, UNDEFINED_PRICE, completed_spot, quote_csv


class InputTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 9, 1, 9, 30, tzinfo=NY)
        self.at = self.start.replace(hour=10)
        self.ns = int(self.at.timestamp()) * 10**9
        self.bar = SimpleNamespace(rtype=33, instrument_id=8, ts_event=self.ns-MINUTE, close=500_000_000_000)
        self.quote = SimpleNamespace(rtype=193, instrument_id=7, ts_recv=self.ns, ts_event=0,
                                     bid_px_00=90_000_000, ask_px_00=100_000_000, bid_sz_00=1, ask_sz_00=3)
        self.symbols = {7:"SPY   260901C00500000"}

    def test_no_lookahead(self):
        future = SimpleNamespace(rtype=33, instrument_id=8, ts_event=self.ns, close=UNDEFINED_PRICE)
        self.assertEqual(completed_spot([self.bar,future],8,self.start,self.at),(Decimal(500),self.at))
        with self.assertRaises(ValueError):
            completed_spot([future],8,self.start,self.at)
        self.bar.ts_event -= 2*MINUTE
        with self.assertRaises(ValueError):
            completed_spot([self.bar],8,self.start,self.at)

    def test_snapshot_end_and_fixed_point(self):
        future = SimpleNamespace(rtype=193, ts_recv=self.ns+MINUTE)
        report = quote_csv([self.quote,future],self.symbols,self.start,self.at)
        row, = csv.DictReader(io.StringIO(report["csv"]))
        self.assertEqual(datetime.fromisoformat(row["timestamp"]),self.at)
        self.assertEqual(Decimal(row["bid"]),Decimal(".09"))
        self.assertEqual(Decimal(row["strike"]),500)
        self.assertFalse(any(report[k] for k in report if k!="csv"))

    def test_ambiguous_or_invalid_inputs(self):
        with self.assertRaises(ValueError):
            quote_csv([self.quote]*2,self.symbols,self.start,self.at)
        for symbol in ("SPY   260902C00500000","QQQ   260901C00500000",""):
            with self.assertRaises(ValueError):
                quote_csv([self.quote],{7:symbol},self.start,self.at)
        for change in (dict(bid_px_00=UNDEFINED_PRICE),dict(ask_sz_00=0),dict(ts_recv=self.ns+1),
                       dict(ask_px_00=1),dict(rtype=33)):
            with self.assertRaises(ValueError):
                quote_csv([SimpleNamespace(**{**vars(self.quote),**change})],self.symbols,self.start,self.at)
