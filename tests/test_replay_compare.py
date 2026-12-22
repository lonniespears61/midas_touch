import unittest
from datetime import date, datetime
from unittest.mock import patch
from midas_core.zero_dte_replay import NY
from midas_core.baseline_replay import STRATEGIES, EntryRejected, ExitUnresolved
from midas_core.replay_compare import compare
from midas_core.investment_metrics import InvestmentResult

class CompareTests(unittest.TestCase):
    def test_all_candidates_and_unresolved(self):
        day=date(2026,9,1)
        item={"session_open":datetime(2026,9,1,9,30,tzinfo=NY),"infrastructure":1}
        def simulate(name,**kwargs):
            if name=="bull_put": raise EntryRejected("no entry")
            if name=="bear_call": raise ExitUnresolved("no exit")
            return InvestmentResult(100,80,20,2)
        with patch("midas_core.replay_compare.baseline_trade",side_effect=simulate):
            result=compare([day],[item])
        self.assertEqual(set(result),set(STRATEGIES))
        self.assertEqual(result["bull_put"]["net"],-1)
        self.assertIsNone(result["bear_call"]["net"])
        self.assertEqual(result["bull_call"]["net"],17)
