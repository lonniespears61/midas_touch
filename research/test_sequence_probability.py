import unittest
import numpy as np
from research.sequence_probability import sequence_rows, count_key, fit_horizon, forecast


class SequenceTests(unittest.TestCase):
    def test_order_and_alignment(self):
        a = [100,101,102,103,104,105,104,103,102,103]
        b = [100,99,100,99,100,99,100,101,102,101]
        sa, va = list(sequence_rows(a, 1))[0]
        sb, vb = list(sequence_rows(b, 1))[0]
        self.assertNotEqual(sa, sb)
        self.assertEqual(count_key(sa), count_key(sb))
        self.assertEqual(count_key(sa), (5,3,0))
        self.assertAlmostEqual(va, 10000/102)
        self.assertAlmostEqual(vb, -10000/102)
        self.assertEqual(list(sequence_rows(a[:-1], 1)), [])

    def test_shrink_and_unseen(self):
        a = [100,101,102,103,104,105,104,103,102,103]
        b = [100,99,100,99,100,99,100,101,102,101]
        m = fit_horizon([('a',a),('b',b)], 1)
        seq, _ = list(sequence_rows(a,1))[0]
        pooled, count, exact = forecast(m, seq)
        np.testing.assert_allclose(count['probability'], [.5,.5,0])
        np.testing.assert_allclose(exact['probability'], [11/21,10/21,0])
        self.assertEqual(exact['n'], 1)
        for s in [(1,-1,1,-1,1,-1,1,1), (0,)*8]:
            pooled, count, exact = forecast(m,s)
            np.testing.assert_allclose(exact['probability'], count['probability'])
            self.assertEqual(exact['n'], 0)
        self.assertTrue(np.isnan(exact['conditional_mean_abs_bp'][2]))

    def test_invalid_and_boundary(self):
        with self.assertRaises(ValueError):
            list(sequence_rows([100]*9+[float('nan')],1))
        m = fit_horizon([('a',[100]*9),('b',[110]*9)],1)
        self.assertEqual(m[0].sum(),0)


if __name__ == '__main__':
    unittest.main()
