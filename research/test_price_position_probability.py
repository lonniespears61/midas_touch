import unittest
import numpy as np
from research.price_position_probability import records, fit_horizon, keys

class PositionTests(unittest.TestCase):
    def test_completed_bar_alignment(self):
        c=np.arange(100.,123.)
        b=np.column_stack((c,c+1,c-1,c,np.ones(len(c))))
        r=list(records(b,1))
        self.assertEqual(len(r),3)
        clock,mag,p,v,outcome=r[0]
        self.assertEqual(clock,0)
        self.assertAlmostEqual(p,20/21)
        self.assertAlmostEqual(v,10000*(119/109.5-1))
        self.assertAlmostEqual(outcome,10000/119)
        changed=b.copy();changed[20:,1]+=100;changed[20:,4]*=100
        self.assertEqual(r[0],list(records(changed,1))[0])
    def test_flat_range_and_training(self):
        b=np.full((23,5),100.)
        r=list(records(b,1))
        self.assertEqual(r[0][2:],(.5,0.,0.))
        edges,ve,base,maps=fit_horizon([('a',b),('b',b)],1)
        self.assertEqual(base['n'],6)
        self.assertTrue(all(sum(f['n'] for f in m.values())==6 for m in maps))
    def test_invalid(self):
        b=np.full((23,5),100.);b[0,1]=90
        with self.assertRaises(ValueError): list(records(b,1))
