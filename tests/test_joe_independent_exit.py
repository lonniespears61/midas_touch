import unittest
from importlib import import_module

joe = import_module("agents.05-trader-joe.joe")


class IndependentExitTests(unittest.TestCase):
    def test_exit_without_prediction(self):
        decision = joe.record_decision("d", "t", "exit", "position review", "v1",
                                       position_review_id="review-1")
        self.assertEqual(decision["input_ids"], ["review-1"])
        self.assertTrue(decision["paper_only"])
        with self.assertRaises(ValueError):
            joe.create_order_intent({"side": "buy_to_open"}, decision)

    def test_entry_and_reverse_still_require_predictions(self):
        for action in ("enter", "reverse"):
            with self.assertRaises(ValueError):
                joe.record_decision("d", "t", action, "review", "v1",
                                    position_review_id="review-1")
        with self.assertRaises(ValueError):
            joe.record_decision("d", "t", "exit", "review", "v1")
