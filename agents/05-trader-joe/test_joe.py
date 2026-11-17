import unittest
from joe import record_decision

class JoeTests(unittest.TestCase):
    def test_records_all_inputs(self):
        row = record_decision("d1","2026-11-17T10:03:00Z","enter","fixture","j1",["p1"],["m1"])
        self.assertEqual(row["input_ids"],["p1","m1"])
        self.assertTrue(row["paper_only"])

    def test_action_requires_evidence(self):
        with self.assertRaises(ValueError):
            record_decision("d1","2026-11-17T10:03:00Z","enter","fixture","j1")

if __name__ == "__main__": unittest.main()

