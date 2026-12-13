import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from midas_core.paper_quote_probe import probe, main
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
        self.assertTrue(r["session_check_passed"])
        self.assertFalse(r["order_authorized"])
    def test_no_delay_proof_no_freshness_and_no_missing_side_inference(self):
        self.row.pop("delay_minutes")
        r=probe(self.stock,lambda s:[],lambda:self.now)
        self.assertEqual(r["underlying"]["quote_status"],"unknown delay")
        self.assertEqual(len(r["missing"]),2)
        self.assertFalse(r["all_quotes_fresh_at_receipt"])
        self.assertFalse(r["session_check_passed"])

    def test_core_requires_overlapping_freshness_and_session(self):
        for hour, minute, second, wait, expected in [
                (14,30,0,1,False), (14,30,1,1,True), (15,0,0,5,False), (20,59,59,1,False)]:
            with self.subTest(hour=hour, minute=minute, second=second, wait=wait):
                start = datetime(2026,12,14,hour,minute,second,tzinfo=timezone.utc)
                end = start + timedelta(seconds=wait)
                self.row.update(quote_time=int(start.timestamp()*1000)-200)
                def options(symbols):
                    return [dict(self.row,symbol=s,quote_time=int(end.timestamp()*1000))
                            for s in symbols.split(",")]
                r = probe(self.stock,options,iter([start,end]).__next__)
                self.assertTrue(r["all_quotes_fresh_at_receipt"])
                self.assertEqual(r["session_check_passed"],expected)
                self.assertFalse(r["order_authorized"])

    def test_weekend_stops_before_client_or_journal(self):
        with patch("sys.argv",["probe","--database","unused.db","--require-core"]), \
             patch("midas_core.paper_quote_probe.datetime") as clock, \
             patch("midas_core.webull_paper.create_trade_client") as client, \
             patch("sqlite3.connect") as connect, patch("builtins.print"):
            clock.now.return_value=datetime(2026,12,12,15,tzinfo=timezone.utc)
            self.assertEqual(main(),1)
            client.assert_not_called()
            connect.assert_not_called()
    def test_rejects_duplicate_or_wrong_contract(self):
        with self.assertRaises(ValueError):
            probe(self.stock,lambda s:[dict(self.row,symbol="SPY")],lambda:self.now)
