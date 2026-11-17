import unittest
from barry import execute_paper
from midas_core.orders import order_fingerprint
def order():return {"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1,"order_type":"limit","limit_price":1.25,"time_in_force":"day","paper_only":True}
def gates(value):
    fp=order_fingerprint(value); return {"id":"v1","valid":True,"order_id":"o1","order_fingerprint":fp},{"id":"r1","approved":True,"order_id":"o1","order_fingerprint":fp}
class BarryTests(unittest.TestCase):
    def test_requires_both_bound_gates(self):
        value=order(); validation,risk=gates(value); validation["valid"]=False
        with self.assertRaises(ValueError):execute_paper("e1","2026-11-17T10:05:00Z",value,validation,risk)
    def test_paper_fill(self):
        value=order(); validation,risk=gates(value); row=execute_paper("e1","2026-11-17T10:05:00Z",value,validation,risk,1.25)
        self.assertEqual(row["status"],"filled"); self.assertEqual(row["mode"],"paper")
if __name__=="__main__":unittest.main()
