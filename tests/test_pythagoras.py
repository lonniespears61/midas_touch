import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from importlib import import_module

from midas_core import evaluation, pythagoras as pi

boaz = import_module("agents.02-mr-jones.boaz_candidates")
jones = import_module("agents.02-mr-jones.jones")


class FoundationTests(unittest.TestCase):
    def setUp(self):
        t = datetime(2026, 3, 19, 13, 33, tzinfo=timezone.utc)
        self.snapshot = pi.Snapshot("worked-example/r1", t, t, t)
        self.bars = [
            dict(timestamp=f"2026-03-19T09:{30+i}:00-04:00", open=o, high=h, low=l, close=c, volume=v)
            for i,(o,h,l,c,v) in enumerate([(10,13,9,11,5),(11,14,10,13,8),(13,13,8,9,0)])
        ]

    def test_worked_bucket_and_jones(self):
        result = pi.completed_bar(self.bars, 3, self.snapshot)
        self.assertEqual(result.status, "ready")
        fields = ["open","high","low","close","volume"]
        self.assertEqual([result.value[k] for k in fields], [10,14,8,9,13])
        self.assertEqual(result.value["end"], self.snapshot.observed_at.isoformat())
        legacy = jones.resample(self.bars, 3)[0]
        self.assertEqual({k:result.value[k] for k in legacy}, legacy)
        for width in (1,5):
            rows = [dict(self.bars[0],timestamp=f"2026-03-19T09:{30+i}:00-04:00") for i in range(width)]
            later = replace(self.snapshot, observed_at=self.snapshot.observed_at+timedelta(minutes=2),
                            available_at=self.snapshot.available_at+timedelta(minutes=2),
                            as_of=self.snapshot.as_of+timedelta(minutes=2))
            actual = pi.completed_bar(rows,width,later).value
            self.assertEqual({k:actual[k] for k in rows[0]}, jones.resample(rows,width)[0])

    def test_partial_gap_and_delayed_receipt(self):
        self.assertEqual(pi.completed_bar(self.bars[:2],3,self.snapshot).status,"incomplete_bucket")
        gap = [*self.bars[:2], self.bars[1]]
        self.assertEqual(pi.completed_bar(gap,3,self.snapshot).status,"incomplete_bucket")
        later = replace(self.snapshot, available_at=self.snapshot.as_of+timedelta(seconds=3))
        result = pi.completed_bar(self.bars,3,later)
        self.assertEqual(result.status,"input_not_available")
        self.assertIsNone(result.value)
        with self.assertRaises(ValueError):
            replace(self.snapshot, as_of=datetime(2026,1,1))

    def test_ema_seed_recurrence_and_invalid_length(self):
        self.assertEqual(pi.ema_series([1,2,6,9],3),[None,None,3,6])
        self.assertEqual(pi.ema([1,2],3,self.snapshot).status,"warmup")
        self.assertEqual(pi.ema([1,2,6,9],3,self.snapshot).value,6)
        with self.assertRaises(ValueError):
            pi.ema_series([1],0)

    def test_macd_first_signal_response(self):
        series = [100]*33+[113]
        line, signal, histogram = pi.macd_series(series)
        self.assertEqual(signal[:33], [None]*33)
        self.assertEqual(line[25:33], [0]*8)
        expected = 2-26/27
        for actual, ref in zip(pi.macd(series,self.snapshot).value,
                               (expected,expected/9,expected*8/9)):
            self.assertAlmostEqual(actual,ref)
        self.assertEqual(pi.macd_series(series),boaz.macd(series))
        self.assertEqual(pi.ema_series(series,12),boaz.ema(series,12))

    def test_units_band_equality_and_abstention(self):
        for unit, expected in [('fraction','-0.01'),('percent','-1'),('basis_points','-100')]:
            result = pi.endpoint_return(100,99,unit,self.snapshot)
            self.assertEqual((result.units,result.value),(unit,Decimal(expected)))
        for end, direction in [('101','hold steady'),('99','hold steady'),('101.01','up'),('98.99','down')]:
            pred = dict(direction=direction,steady_band_percent=1)
            self.assertTrue(pi.grade_direction(pred,100,end,self.snapshot).value)
            self.assertEqual(pi.direction_success(pred,100,end),evaluation.direction_success(pred,100,end))
        self.assertEqual(pi.grade_direction({'direction':'no prediction'},100,99,self.snapshot).status,'ungraded')
        with self.assertRaises(ValueError):
            pi.endpoint_return(0,1,'percent',self.snapshot)

    def test_unaligned_bucket_and_impossible_availability(self):
        shifted = [dict(r, timestamp=r["timestamp"].replace(":00-", ":45-")) for r in self.bars]
        self.assertEqual(pi.completed_bar(shifted, 3, self.snapshot).status, "incomplete_bucket")
        early = self.snapshot.observed_at - timedelta(seconds=1)
        with self.assertRaisesRegex(ValueError, "before its end"):
            pi.completed_bar(self.bars, 3, replace(self.snapshot, observed_at=early, available_at=early))

    def test_cutoff_applies_to_nonbar_measurements(self):
        delayed = replace(self.snapshot, available_at=self.snapshot.as_of+timedelta(seconds=1))
        for result in (pi.ema([3],1,delayed), pi.macd([3]*34,delayed),
                       pi.endpoint_return(100,101,"percent",delayed),
                       pi.grade_direction({"direction":"up"},100,101,delayed)):
            self.assertEqual(result.snapshot.input_id, "worked-example/r1")
            self.assertEqual(result.status, "input_not_available")
            self.assertIsNone(result.value)
