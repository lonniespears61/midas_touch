import unittest
import numpy as np
from research.magnitude_probability import rows, group, fit_horizon

class MagnitudeTests(unittest.TestCase):
    def test_alignment_and_magnitude(self):
        c = [100,101,102,103,104,105,104,103,102,103]
        r = list(rows(c,1))
        self.assertEqual(len(r),1)
        key,(net,path),v = r[0]
        self.assertEqual(key,(5,3,0))
        self.assertAlmostEqual(net,200)
        self.assertAlmostEqual(path,sum(abs(10000*(b/a-1)) for a,b in zip(c[:8],c[1:9])))
        self.assertAlmostEqual(v,10000/102)
        self.assertEqual(list(rows(c[:-1],1)),[])
    def test_training_bins(self):
        a = [100,101,102,103,104,105,104,103,102,103]
        b = [100,102,104,106,108,110,108,106,104,103]
        edges,pool,counts,groups = fit_horizon([('a',a),('b',b)],1)
        self.assertEqual(pool[0].sum(),2)
        self.assertEqual(len(groups),2)
        self.assertEqual(group(list(rows(a,1))[0][1],edges),(0,0))
        self.assertEqual(group(list(rows(b,1))[0][1],edges),(2,2))
    def test_invalid(self):
        with self.assertRaises(ValueError):
            list(rows([100]*9+[np.nan],1))
        with self.assertRaises(ValueError):
            fit_horizon([('a',[100]*9),('b',[110]*9)],1)
