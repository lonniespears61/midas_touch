import unittest
import numpy as np
from research.intraday_momentum import daily_rows, fit


class MomentumTests(unittest.TestCase):
    def test_alignment_and_shortened_prior(self):
        a=np.full(210,100.)
        b=np.full(390,110.);b[29]=105.;b[359]=110.;b[-1]=111.
        d,x,y=list(daily_rows([('a',a),('b',b)]))[0]
        self.assertEqual(d,'b')
        self.assertAlmostEqual(x,500.)
        self.assertAlmostEqual(y,10000/110)
        self.assertEqual(list(daily_rows([('a',b),('b',a)])),[])
    def test_linear_fit_and_probabilities(self):
        a=[('a',-1,-2),('b',1,2)]
        i,s,m,p,g=fit(a)
        self.assertAlmostEqual(s,2)
        self.assertAlmostEqual(i,0)
        self.assertAlmostEqual(m,0)
        np.testing.assert_allclose(g[1]['probability'],[11/21,10/21,0])
    def test_invalid(self):
        with self.assertRaises(ValueError): list(daily_rows([('a',[1]*389)]))
        with self.assertRaises(ValueError): fit([('a',1,1),('b',1,2)])
