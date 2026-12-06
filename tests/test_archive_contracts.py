import unittest
from midas_core.archive_contracts import discover_contracts

class TestContracts(unittest.TestCase):
    def test_chain(self):
        symbols=["SPY261204C00600000","SPY261204P00600000"]
        result=discover_contracts("2026-12-04T15:30:00+00:00",
            lambda day:dict(symbols=symbols,complete=True),lambda:True)
        self.assertEqual(result,(tuple(symbols),True))
    def test_wrong_expiration(self):
        result=discover_contracts("2026-12-04T15:30:00+00:00",
            lambda day:dict(symbols=["SPY261205C00600000"],complete=True),lambda:True)
        self.assertEqual(result,((),False))
    def test_partial(self):
        result=discover_contracts("2026-12-04T15:30:00+00:00",
            lambda day:dict(symbols=["SPY261204C00600000"],complete=False),lambda:True)
        self.assertFalse(result[1])
    def test_budget(self):
        self.assertEqual(discover_contracts("2026-12-04T15:30:00+00:00",
            lambda _:self.fail("Unexpected API request"),lambda:False),((),False))
