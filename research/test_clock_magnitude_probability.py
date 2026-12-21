import unittest
import numpy as np
from research.clock_magnitude_probability import clock_rows,fit_horizon

class ClockTests(unittest.TestCase):
    def test_clock_boundary(self):
        r=list(clock_rows(np.arange(100.,132.),1))
        self.assertEqual(r[0][0],0)
        self.assertEqual(r[20][0],0) # 09:59
        self.assertEqual(r[21][0],1) # 10:00
        self.assertEqual(len(r),23)
    def test_same_session_and_counts(self):
        a=np.arange(100.,132.)
        edges,pool,mags,clocks,joints=fit_horizon([('a',a),('b',a)],1)
        self.assertEqual(pool[0].sum(),46)
        self.assertEqual(clocks[0][0].sum(),42)
        self.assertEqual(clocks[1][0].sum(),4)
        self.assertEqual(sum(v[0].sum() for v in joints.values()),46)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            list(clock_rows([100]*9+[np.nan],1))
