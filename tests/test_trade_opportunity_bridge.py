from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest

from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import EquityInstrument,OptionContract,CostEstimate
from midas_core.trade_opportunity_bridge import SnapshotScope,evaluate,FEED,_multiplier,_integer,Ineligible

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","listing-1")
C=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
NOW=T+60*M+2*S


class SnapshotBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"collector.sqlite3"
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE captures(received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))")
            db.execute("CREATE INDEX captures_market_cursor ON captures(category,symbol,kind,received)")
        db.close()

    def scope(self,instrument=E,**kwargs):
        fields=dict(instrument=instrument,provider_instrument_id="1001",
                    valid_from=T,verified_at=T,verification_id="fixture-verification",
                    size_unit="shares" if instrument==E else "contracts")
        fields.update(kwargs)
        return SnapshotScope(**fields)

    def capture(self,minute,bid="2.19",ask="2.20",*,scope=None,receipt_seconds=1,
                status="received_unverified",kind="snapshot",**changes):
        scope=scope or self.scope()
        t=T+minute*M
        receipt=_iso(t+receipt_seconds*S)
        row=dict(symbol=scope.symbol,provider=FEED,received_at=receipt,
                 session="regular",instrument_id=1001,quote_time=int(t.timestamp()*1000),
                 delay_minutes=0,bid=bid,ask=ask,bid_size=500,ask_size=500,
                 currency="USD",contract=None)
        if scope.category=="US_OPTION":
            row["contract"]=dict(symbol=C.provider_id,underlying_symbol="SPY",
                                 expiration_date=C.expiration.isoformat(),option_type="CALL",
                                 strike_price="730",multiplier=100,instrument_id=1001)
        row.update(changes)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO captures VALUES (?,?,?,?,?,?)",
                       (receipt,scope.category,scope.symbol,kind,status,json.dumps(row)))
        db.close()

    def populate(self,scope=None):
        for minute,bid,ask in [(0,"2.19","2.20"),(5,"2.35","2.36"),
                              (10,"2.19","2.20"),(15,"2.10","2.11"),
                              (60,"2.19","2.20")]:
            self.capture(minute,bid,ask,scope=scope)

    def run_bridge(self,scope=None,**kwargs):
        fields=dict(costs=CostEstimate("test",100,"1",".5",".5"),horizon_minutes=5,
                    exit_cutoff=T+120*M,min_support=2,lookback=timedelta(hours=2),
                    clock=lambda:NOW)
        fields.update(kwargs)
        return evaluate(self.path,scope or self.scope(),**fields)

    def test_reads_existing_capture_shape_without_mutating_or_future_data(self):
        self.populate()
        self.capture(61,"9","10")
        self.capture(2,kind="history")
        self.capture(0,receipt_seconds=2) # duplicate quote event
        before=self.path.read_bytes()
        result=self.run_bridge()
        self.assertEqual(result["status"],"research_candidate")
        self.assertEqual(result["rows"],6)
        self.assertEqual(result["eligible_events"],5)
        self.assertEqual(result["matched_pairs"],2)
        self.assertEqual(result["excluded"],{"repeated_quote_event":1})
        a=result["assessment"]
        self.assertEqual(Decimal(a["expected_net_profit"]),Decimal(".5"))
        self.assertEqual(a["provenance"],"synthetic")
        self.assertFalse(a["order_authorized"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_unknown_delay_and_missing_size_are_not_imputed(self):
        self.populate()
        self.capture(20,delay_minutes=None)
        self.capture(21,bid_size=None)
        self.capture(22,quote_time=int((T+22*M).timestamp()))
        self.capture(23,instrument_id=9999)
        self.capture(24,provider="unknown")
        result=self.run_bridge()
        self.assertEqual(result["matched_pairs"],2)
        self.assertEqual(result["excluded"],{
            "unknown_or_nonzero_delay":1,"missing_quote_side_or_size":1,
            "unknown_quote_timestamp":1,"instrument_identity_mismatch":1,
            "unverified_source_or_symbol":1})

    def test_invalid_latest_capture_never_falls_back(self):
        self.populate()
        self.capture(60,receipt_seconds=2,delay_minutes=None)
        result=self.run_bridge()
        self.assertEqual(result["status"],"no_fresh_eligible_current_quote")
        self.assertIsNone(result["assessment"])

    def test_conflicting_event_excluded_without_rewriting_history(self):
        self.populate()
        self.capture(0,"2.18","2.20",receipt_seconds=2)
        result=self.run_bridge()
        self.assertEqual(result["excluded"]["conflicting_quote_event"],1)
        self.assertEqual(result["matched_pairs"],1)
        self.assertEqual(result["status"],"insufficient_evidence")
        self.assertIsNone(result["assessment"]["probability_net_profit"])

    def test_option_metadata_and_contract_quantity(self):
        scope=self.scope(C)
        self.populate(scope)
        self.capture(20,scope=scope,contract=None)
        result=self.run_bridge(scope,costs=CostEstimate("test",1,"1",".5",".5"))
        self.assertEqual(result["excluded"]["missing_contract_metadata"],1)
        self.assertEqual(result["assessment"]["quantity_unit"],"contracts")
        self.assertEqual(Decimal(result["assessment"]["expected_net_profit"]),Decimal(".5"))

    def test_integral_decimal_multiplier_is_metadata_only(self):
        for value in (100, "100", "100.0000000000"):
            self.assertEqual(_multiplier(value), 100)
        for value in ("100.01", "NaN", "Infinity", "1e2", "100.", True, 100.0, None):
            with self.subTest(value=value), self.assertRaises(Ineligible):
                _multiplier(value)
        with self.assertRaises(Ineligible):
            _integer("100.0000000000")

    def test_provider_decimal_multiplier_reaches_quote_assessment(self):
        scope=self.scope(C)
        self.populate(scope)
        contract=dict(symbol=C.provider_id,underlying_symbol="SPY",
                      expiration_date=C.expiration.isoformat(),option_type="CALL",
                      strike_price="730",multiplier="100.0000000000",instrument_id=1001)
        self.capture(60,"2.19","2.20",scope=scope,receipt_seconds=2,contract=contract)
        result=self.run_bridge(scope,costs=CostEstimate("test",1,"1",".5",".5"))
        self.assertEqual(result["status"],"research_candidate")
        self.assertEqual(result["excluded"],{"repeated_quote_event":1})
        self.assertFalse(result["assessment"]["order_authorized"])

    def test_no_unverified_scope_or_unbounded_index_scan(self):
        with self.assertRaises(ValueError):
            self.scope(size_unit="contracts")
        with self.assertRaises(ValueError):
            self.run_bridge(self.scope(verified_at=NOW+S))
        with sqlite3.connect(self.path) as db:
            db.execute("DROP INDEX captures_market_cursor")
        db.close()
        self.assertEqual(self.run_bridge()["status"],"missing_bounded_market_index")

    def test_outdated_quote_no_retrospective_forecast(self):
        self.populate()
        result=self.run_bridge(clock=lambda:NOW+10*S)
        self.assertEqual(result["status"],"no_fresh_eligible_current_quote")
        self.assertIsNone(result["assessment"])


if __name__=="__main__":
    unittest.main()
