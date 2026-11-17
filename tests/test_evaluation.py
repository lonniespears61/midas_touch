import unittest

from midas_core.evaluation import (
    contribution_summary, observed_combinations, retention_action,
    total_actual_cost, validate_records,
)


class EvaluationTests(unittest.TestCase):
    def test_lineage_and_lookahead(self):
        rows = [
            {"id":"s1","agent":"Cronkite","type":"input","timestamp":"2026-11-17T10:00:00Z","rules_version":"c1","input_ids":[]},
            {"id":"p1","agent":"Carnac","type":"output","timestamp":"2026-11-17T10:01:00Z","rules_version":"v1","input_ids":["s1"]},
        ]
        self.assertTrue(validate_records(rows))
        rows[0]["timestamp"] = "2026-11-17T10:02:00Z"
        with self.assertRaises(ValueError): validate_records(rows)

    def test_only_observed_combinations(self):
        combos = observed_combinations(["war-a","war-b","rumor"], 3)
        self.assertEqual(len(combos), 7)
        self.assertIn(["rumor","war-a","war-b"], combos)

    def test_combination_uses_final_true_net(self):
        rows = contribution_summary([
            {"signal_ids":["war","rumor"],"true_net":8},
            {"signal_ids":["war"],"true_net":-2},
        ])
        war = next(r for r in rows if r["signal_ids"] == ["war"])
        pair = next(r for r in rows if r["signal_ids"] == ["rumor","war"])
        self.assertEqual(war["associated_total_true_net_non_additive"], 6.0)
        self.assertEqual(pair["associated_total_true_net_non_additive"], 8.0)
        self.assertIsNotNone(pair["conditional_lift"])

    def test_actual_and_pending_costs(self):
        total, pending = total_actual_cost([
            {"id":"hosting","actual_amount":12},
            {"id":"unknown","actual_amount":None},
        ])
        self.assertEqual(total, 12.0)
        self.assertEqual(pending, ["unknown"])

    def test_retention_is_dependency_and_value_aware(self):
        base = {"id":"x","evaluation_complete":True,"expires_at":"2026-11-01T00:00:00Z"}
        self.assertEqual(retention_action(base,"2026-11-17T00:00:00Z"),"delete")
        self.assertEqual(retention_action({**base,"learned_value":True},"2026-11-17T00:00:00Z"),"summarize")
        self.assertEqual(retention_action(base,"2026-11-17T00:00:00Z",["x"]),"keep")


if __name__ == "__main__":
    unittest.main()
