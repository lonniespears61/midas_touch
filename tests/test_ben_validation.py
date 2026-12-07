import unittest
from datetime import date, timedelta
from midas_core.ben_validation import ValidationPlan, evaluate

class BenValidationTests(unittest.TestCase):
    def plan(self, n):
        return ValidationPlan(tuple(date(2026, 1, 1)+timedelta(days=i) for i in range(n)), 25, 10)

    def test_small_sample_cannot_qualify(self):
        p = self.plan(2)
        r = evaluate(p, [(d, 100) for d in p.sessions])
        self.assertFalse(r["sample_sufficient"])
        self.assertFalse(r["target_supported_under_iid_assumptions"])

    def test_missing_duplicate_or_reordered_days(self):
        p = self.plan(3)
        a,b,c = p.sessions
        for rows in [[(a,1),(c,1)],[(a,1),(a,1),(c,1)],[(b,1),(a,1),(c,1)]]:
            with self.assertRaises(ValueError):
                evaluate(p, rows)

    def test_idle_days_and_costs_in_mean(self):
        p = self.plan(3)
        r = evaluate(p, list(zip(p.sessions, [12,-2,-1])))
        self.assertEqual(r["mean_daily_net"], 3)

    def test_strong_synthetic_results_never_activate(self):
        p = self.plan(100)
        r = evaluate(p, [(d,30) for d in p.sessions])
        self.assertTrue(r["target_supported_under_iid_assumptions"])
        self.assertFalse(r["activation_authorized"])

    def test_nonfinite_and_boolean_rejected(self):
        p = self.plan(1)
        for v in [float("nan"), float("inf"), True]:
            with self.assertRaises(ValueError):
                evaluate(p, [(p.sessions[0],v)])

    def test_target_not_established_by_mean_alone(self):
        p = self.plan(100)
        r = evaluate(p, [(d,11) for d in p.sessions])
        self.assertFalse(r["target_supported_under_iid_assumptions"])

if __name__ == "__main__":
    unittest.main()
