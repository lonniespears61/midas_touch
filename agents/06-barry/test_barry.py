import unittest
from barry import execute_paper

class BarryTests(unittest.TestCase):
    def test_requires_both_gates(self):
        order={"order_id":"o1"}
        with self.assertRaises(ValueError):
            execute_paper("e1","2026-11-17T10:05:00Z",order,{"id":"v1","valid":False},{"id":"r1","approved":True})
    def test_paper_fill(self):
        row=execute_paper("e1","2026-11-17T10:05:00Z",{"order_id":"o1"},{"id":"v1","valid":True},{"id":"r1","approved":True},1.25)
        self.assertEqual(row["status"],"filled")
        self.assertEqual(row["mode"],"paper")

if __name__ == "__main__": unittest.main()
