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

    def test_explicit_sizes_preserved_separately_from_freshness(self):
        def read(symbols):
            return [dict(self.row,symbol=s,bid_size="3",ask_size=0)
                    for s in symbols.split(",")]
        report=probe(self.stock,read,lambda:self.now)
        self.assertTrue(report["session_check_passed"])
        for symbol, row in report["options"].items():
            self.assertEqual((row["bid_size"],row["ask_size"]),(3,0))
            self.assertEqual(report["displayed_liquidity"][symbol],
                             {"bid":"available","ask":"empty"})
        self.assertFalse(report["order_authorized"])

    def test_missing_and_invalid_sizes_not_inferred(self):
        for value in (None, True, -1, 1.5, "NaN", "Infinity", "bad", {}):
            with self.subTest(value=value):
                report=probe(self.stock,lambda s:[dict(self.row,symbol=x,bid_size=value)
                             for x in s.split(",")],lambda:self.now)
                for symbol, row in report["options"].items():
                    self.assertIsNone(row["bid_size"])
                    self.assertIsNone(row["ask_size"])
                    self.assertEqual(report["displayed_liquidity"][symbol],
                                     {"bid":"unverified","ask":"unverified"})
                self.assertFalse(report["order_authorized"])

    def test_exact_held_contract_in_same_bulk_request(self):
        seen=[]
        def read(symbols):
            seen.append(symbols)
            return [dict(self.row,symbol=s,bid_size=2,ask_size=1) for s in symbols.split(",")]
        report=probe(self.stock,read,lambda:self.now,
                     exact_contracts=["SPY   261207C00500000","SPY261207C00501000"])
        self.assertEqual(seen,["SPY261207C00501000,SPY261207P00501000,SPY261207C00500000"])
        self.assertEqual(report["options"]["SPY261207C00500000"]["bid_size"],2)
        self.assertTrue(report["session_check_passed"])

    def test_missing_exact_contract_not_verified(self):
        report=probe(self.stock,lambda s:[dict(self.row,symbol=x) for x in s.split(",")[:2]],
                     lambda:self.now,exact_contracts=["SPY261207C00500000"])
        self.assertEqual(report["missing"],["SPY261207C00500000"])
        self.assertFalse(report["session_check_passed"])

    def test_wrong_expiration_or_underlying_rejected_before_options_call(self):
        for contract in ("SPY261208C00500000","QQQ261207C00500000","SPY",None):
            with self.subTest(contract=contract), patch("builtins.print"):
                calls=[]
                with self.assertRaises(ValueError):
                    probe(self.stock,lambda s:calls.append(s),lambda:self.now,
                          exact_contracts=[contract])
                self.assertEqual(calls,[])
