import unittest
from datetime import datetime, timezone
from midas_core.paper_quote_probe import probe
class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,7,15,tzinfo=timezone.utc)
        self.row=dict(bid="1",ask="1.1",quote_time=int(self.now.timestamp()*1000)-200,delay_minutes=0)
        self.stock=lambda:[dict(self.row,symbol="SPY",price="500.5")]
    def test_bulk_pair_and_verified_clocks(self):
        seen=[]
        def read(symbols):
            seen.append(symbols)
            return [dict(self.row,symbol=s) for s in symbols.split(",")]
        r=probe(self.stock,read,lambda:self.now)
        self.assertEqual(seen,["SPY261207C00501000,SPY261207P00501000"])
        self.assertTrue(r["all_quotes_fresh_at_receipt"])
        self.assertFalse(r["order_authorized"])
    def test_no_delay_proof_no_freshness_and_no_missing_side_inference(self):
        self.row.pop("delay_minutes")
        r=probe(self.stock,lambda s:[],lambda:self.now)
        self.assertEqual(r["underlying"]["quote_status"],"unknown delay")
        self.assertEqual(len(r["missing"]),2)
        self.assertFalse(r["all_quotes_fresh_at_receipt"])
    def test_rejects_duplicate_or_wrong_contract(self):
        with self.assertRaises(ValueError):
            probe(self.stock,lambda s:[dict(self.row,symbol="SPY")],lambda:self.now)
