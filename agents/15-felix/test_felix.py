import unittest
from felix import validate_order
from midas_core.orders import order_fingerprint
def order(): return {"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1,"order_type":"limit","limit_price":1.25,"time_in_force":"day"}
def risk(value): return {"id":"r1","approved":True,"order_id":value["order_id"],"order_fingerprint":order_fingerprint(value)}
class FelixTests(unittest.TestCase):
    def test_validates_without_discretion(self):
        value=order(); self.assertTrue(validate_order("v1","2026-11-17T10:04:00Z",value,{},[],risk(value))["valid"])
    def test_blocks_duplicate(self):
        value=order(); row=validate_order("v1","2026-11-17T10:04:00Z",value,{},[["SPY-C","buy_to_open"]],risk(value)); self.assertIn("duplicate_unresolved_order",row["errors"])
if __name__=="__main__":unittest.main()
