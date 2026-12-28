import unittest
from datetime import date
from decimal import Decimal
from midas_core.investment_metrics import InvestmentResult
from midas_core.replay_daily import SessionResult, aggregate

class DailyReplayTests(unittest.TestCase):
    def test_costs_and_idle(self):
        a,b=date(2026,9,1),date(2026,9,2)
        rows=[SessionResult(a,"closed",1,InvestmentResult(100,80,20,2,0,1)),SessionResult(b,"idle",1)]
        self.assertEqual(aggregate((a,b),rows)["mean_daily_net"],Decimal("7.5"))
    def test_unresolved_not_zero(self):
        a,b=date(2026,9,1),date(2026,9,2)
        rows=[SessionResult(a,"idle",1),SessionResult(b,"unresolved",1)]
        self.assertIsNone(aggregate((a,b),rows)["net"])
        with self.assertRaises(ValueError):
            aggregate((a,b),rows[:1])
    def test_double_cost_rejected(self):
        with self.assertRaises(ValueError):
            SessionResult(date(2026,9,1),"closed",1,InvestmentResult(100,80,20,2,1,1))
