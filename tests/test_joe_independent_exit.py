import unittest
from importlib import import_module

joe = import_module("agents.05-trader-joe.joe")


class IndependentExitTests(unittest.TestCase):
    def test_exit_without_prediction(self):
        decision = joe.record_decision("d", "t", "exit", "position review", "v1",
                                       position_review_id="review-1", position_evidence={"review_id":"review-1", "paper_only":True, "paper_account_id":"paper", "contract_id":"exact", "available_quantity":1})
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

    def test_exit_identity_and_quantity_bound(self):
        evidence = dict(review_id="r", paper_only=True, paper_account_id="paper",
                        contract_id="exact", available_quantity=1)
        decision = joe.record_decision("d", "t", "exit", "review", "v1",
                                       position_review_id="r", position_evidence=evidence)
        order = dict(order_id="o", paper_account_id="paper", contract_id="exact",
                     quantity=1, side="sell_to_close", order_type="limit", time_in_force="day")
        self.assertEqual(joe.create_order_intent(order, decision)["position_review_id"], "r")
        for change in (dict(quantity=2), dict(contract_id="other"), dict(paper_account_id="other")):
            with self.assertRaises(ValueError):
                joe.create_order_intent({**order, **change}, decision)
        with self.assertRaises(ValueError):
            joe.record_decision("d", "t", "exit", "review", "v1", position_review_id="r")
