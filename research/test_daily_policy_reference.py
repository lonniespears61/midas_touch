import unittest
from decimal import Decimal as D
from research.daily_policy_reference import Policy

class DailyPolicyTests(unittest.TestCase):
    def test_loss_boundary(self):
        p = Policy()
        self.assertTrue(p.entry_allowed(D("-5"), D("5")))
        self.assertFalse(p.entry_allowed(D("-5"), D("5.01")))
        self.assertFalse(p.entry_allowed(D("-10"), D("0")))

    def test_invalid_inputs(self):
        p = Policy()
        for value in (D("NaN"), D("Infinity"), None, "0"):
            self.assertFalse(p.entry_allowed(value, D("1")))
            self.assertFalse(p.entry_allowed(D("0"), value))
        self.assertFalse(p.entry_allowed(D("0"), D("-1")))

    def test_escalation(self):
        p = Policy()
        for n in range(1, 5):
            p = p.anomaly()
            self.assertEqual(p.remaining_sessions, n)
            self.assertFalse(p.entry_allowed(D("0"), D("1")))
            p = p.complete_research(False)
            for _ in range(n):
                p = p.complete_suspended_session()
            self.assertEqual(p.anomalies, n)
            self.assertEqual(p.entry_allowed(D("0"), D("1")), n < 4)
        with self.assertRaises(PermissionError):
            p.authorize_resume(authorized=False)
        self.assertTrue(p.authorize_resume(authorized=True).entry_allowed(D("0"), D("1")))

    def test_research_hold(self):
        p = Policy().anomaly().complete_suspended_session()
        self.assertFalse(p.entry_allowed(D("0"), D("1")))
        self.assertFalse(p.complete_research(True).entry_allowed(D("0"), D("1")))
        self.assertTrue(p.complete_research(False).entry_allowed(D("0"), D("1")))

if __name__ == "__main__":
    unittest.main()
