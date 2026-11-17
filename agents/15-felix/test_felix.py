import unittest
from felix import validate_order

class FelixTests(unittest.TestCase):
    def test_validates_without_discretion(self):
        order={"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1}
        row=validate_order("v1","2026-11-17T10:04:00Z",order,{},[],"r1")
        self.assertTrue(row["valid"])
    def test_blocks_duplicate(self):
        order={"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1}
        row=validate_order("v1","2026-11-17T10:04:00Z",order,{},[["SPY-C","buy_to_open"]],"r1")
        self.assertIn("duplicate_unresolved_order",row["errors"])

if __name__ == "__main__": unittest.main()

