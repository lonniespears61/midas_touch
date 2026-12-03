import unittest
from midas_core.position_observation import observe_positions


class PositionObservationTests(unittest.TestCase):
    def test_missing_quote_does_not_block_other_positions(self):
        positions = [dict(paper_only=True, paper_account_id="paper",
                          contract_id=symbol, quantity=1, available_quantity=1)
                     for symbol in ("A", "B")]
        def quote(symbol):
            if symbol == "A":
                raise TimeoutError()
            return dict(symbol=symbol, bid="1.25", ask="1.35",
                        quote_time=10000, delay_minutes=0)
        results = observe_positions(positions, 11000, quote,
                                    lambda p: dict(acquisition_total="100", closing_cost="1"))
        self.assertEqual([r["status"] for r in results], ["unavailable", "valued"])
        self.assertEqual(results[1]["estimated_net_profit"], "24.00")
        self.assertTrue(all(r["order_authorized"] is False for r in results))
