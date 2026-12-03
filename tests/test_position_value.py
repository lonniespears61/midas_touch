import unittest
from decimal import Decimal
from midas_core.position_value import liquidation_evidence


class PositionValueTests(unittest.TestCase):
    def setUp(self):
        self.position = dict(paper_only=True, paper_account_id="paper",
                             contract_id="SPY", quantity=2, available_quantity=1)
        self.quote = dict(symbol="SPY", bid="1.25", ask="1.35",
                          quote_time=10000, delay_minutes=0)

    def evaluate(self, **kwargs):
        return liquidation_evidence(self.position, self.quote, 11000,
                                    **{"acquisition_total": "110.65",
                                       "closing_cost": "1.65", **kwargs})

    def test_net_profit_and_no_order_authority(self):
        result = self.evaluate()
        self.assertEqual(Decimal(result["estimated_net_profit"]), Decimal("12.70"))
        self.assertIs(result["order_authorized"], False)
        self.assertEqual(result["quantity"], 1)

    def test_loss(self):
        self.assertEqual(Decimal(self.evaluate(acquisition_total="140")["estimated_net_profit"]),
                         Decimal("-16.65"))

    def test_invalid_quote(self):
        for changes in ({"quote_time": 5999}, {"quote_time": 11001},
                        {"delay_minutes": 15}, {"symbol": "OTHER"},
                        {"bid": "NaN"}, {"bid": "1.50"}):
            with self.subTest(changes=changes):
                original = self.quote.copy()
                self.quote.update(changes)
                with self.assertRaises(ValueError):
                    self.evaluate()
                self.quote = original

    def test_invalid_position(self):
        for changes in ({"paper_only": False}, {"available_quantity": 0},
                        {"available_quantity": 3}, {"paper_account_id": ""}):
            with self.subTest(changes=changes):
                original = self.position.copy()
                self.position.update(changes)
                with self.assertRaises(ValueError):
                    self.evaluate()
                self.position = original

    def test_invalid_cost(self):
        for kwargs in ({"acquisition_total": "NaN"}, {"acquisition_total": 0},
                       {"closing_cost": -1}, {"closing_cost": "Infinity"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.evaluate(**kwargs)
