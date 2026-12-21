import unittest
import numpy as np
from research.volume_probability import volume_sums, volume_reference, records, fit_horizon

class VolumeTests(unittest.TestCase):
    def test_alignment_no_future_volume(self):
        c=np.arange(100.,112.)
        v=np.arange(1.,13.)
        ref=volume_reference([('a',c,np.ones(len(c))*2)])
        a=list(records(c,v,1,ref))
        self.assertEqual(len(a),3)
        self.assertAlmostEqual(a[0][2],sum(range(2,10))/16)
        altered=v.copy(); altered[9:]=10000
        self.assertEqual(a[0],list(records(c,altered,1,ref))[0])
    def test_reference_is_slot_specific_and_early_close_safe(self):
        a=np.arange(100.,112.)
        b=a[:10]
        ref=volume_reference([('a',a,np.ones(12)*2),('b',b,np.ones(10)*4)])
        self.assertEqual(ref[8],24)
        self.assertEqual(ref[11],16)
        edges,ve,base,maps=fit_horizon([('a',a,np.ones(12)*2),('b',b,np.ones(10)*4)],1,ref)
        self.assertEqual(base['n'],4)
        self.assertTrue(all(sum(f['n'] for f in m.values())==4 for m in maps))
    def test_invalid(self):
        with self.assertRaises(ValueError): volume_sums([1,0])
        with self.assertRaises(ValueError): list(records([1]*10,[2]*9,1,{}))
