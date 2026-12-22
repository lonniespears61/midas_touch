import unittest
from decimal import Decimal
from midas_core.investment_metrics import InvestmentResult, permitted_units

class InvestmentTests(unittest.TestCase):
    def test_net_roi(self):
        r=InvestmentResult(200,100,14,1,2,1)
        self.assertEqual(r.net,10)
        self.assertEqual(r.return_on_investment,Decimal('.05'))
        self.assertEqual(r.return_on_risk,Decimal('.1'))
    def test_idle(self):
        r=InvestmentResult(0,0,0,infrastructure=1)
        self.assertEqual(r.net,-1)
        self.assertIsNone(r.return_on_investment)
    def test_loss(self):
        self.assertEqual(InvestmentResult(200,100,-20).return_on_investment,Decimal('-.1'))
    def test_invalid(self):
        for v in (-1,True,float('nan'),float('inf')):
            with self.assertRaises(ValueError): InvestmentResult(v,0,0)
    def test_idle_exposure(self):
        with self.assertRaises(ValueError): InvestmentResult(0,1,0)
    def test_sizing(self):
        args=dict(unit_capital=100,unit_max_loss=50,investment_limit=350,risk_limit=120)
        self.assertEqual(permitted_units(**args,buying_power=10000),2)
        self.assertEqual(permitted_units(**args,buying_power=150),1)
        self.assertEqual(permitted_units(**args,buying_power=99),0)
    def test_invalid_sizing(self):
        with self.assertRaises(ValueError): permitted_units(unit_capital=0,unit_max_loss=1,investment_limit=100,risk_limit=100,buying_power=100)
