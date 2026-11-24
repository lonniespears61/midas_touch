"""Synthetic timing, session-boundary and candidate parity checks."""
import unittest
import numpy as np
from wp2b_baseline import analyze, forward, signals
from boaz_candidates import measure


class TimingTests(unittest.TestCase):
    def test_exact_forward_endpoint(self):
        np.testing.assert_allclose(forward(np.array([100, 200, 102, 198]), 2), [200, -100])

    def test_gap_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Incomplete regular session'):
            analyze([('sample', [{'session':'regular','bar_end_utc':'2026-03-19T14:00:00+00:00'}])])

    def test_no_future_inputs_and_boaz_parity(self):
        c = np.random.default_rng(4).normal(0, 0.1, 300).cumsum()+100
        bars = np.column_stack([c,c+1,c-1,c,np.ones(len(c))])
        full = signals(bars)
        for n in (25, 41, 205):
            prefix = signals(bars[:n])
            for name in full:
                np.testing.assert_allclose(full[name][:n],prefix[name])
            original = measure([{'close':p} for p in c[:n]],c[:n].mean())
            self.assertEqual(prefix['BOAZ EMA stack'][-1],original['votes']['ema_stack'])
            self.assertEqual(prefix['BOAZ widening bands'][-1],original['votes']['bollinger'])
            if n>=41:
                self.assertEqual(prefix['MACD histogram'][-1],original['votes']['macd'])
