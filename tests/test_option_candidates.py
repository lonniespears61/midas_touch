import unittest
from datetime import date
from midas_core.option_candidates import structure, Exposure, admit
from midas_core.zero_dte_replay import maximum_expiration_loss

class CandidateTests(unittest.TestCase):
    def test_structures(self):
        for name,n in [('bull_put',2),('bear_call',2),('bull_call',2),('bear_put',2),('iron_condor',4),('iron_butterfly',4)]:
            legs=structure(name,date(2026,1,5),500,1,2)
            self.assertEqual(len(legs),n)
            self.assertEqual(maximum_expiration_loss(legs,0),100 if name not in ('bull_call','bear_put') else 0)
    def test_limits(self):
        self.assertEqual(admit(1000,[],[],Exposure(200,200),1000),())
        self.assertIn('per_trade',admit(1000,[],[],Exposure(201,100),1000))
        self.assertIn('aggregate_risk',admit(1000,[Exposure(200,150)],[Exposure(150,100)],Exposure(100,75),1000))
        self.assertEqual(admit(1000,[Exposure(200,150)],[Exposure(150,100)],Exposure(100,50),1000),())
    def test_available(self):
        self.assertIn('available_capital',admit(1000,[Exposure(950,0)],[],Exposure(100,50),1000))
        self.assertIn('buying_power',admit(1000,[],[],Exposure(100,50),99))
    def test_invalid(self):
        with self.assertRaises(ValueError): Exposure(100,101)
        with self.assertRaises(ValueError): structure('iron_condor',date(2026,1,5),500,1)
