import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from pathlib import Path

from midas_core.launch_ledger import initialize, save, read
from midas_core.joe_observation_bridge import evaluate, KIND
from midas_core.joe_baseline_decisions import VERSION


class ObservationBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.path=Path(self.tmp.name)/"launch.db"
        self.db=sqlite3.connect(self.path)
        self.now=datetime(2026,12,14,15,0,2,tzinfo=timezone.utc)
        self.day="2026-12-14"
        self.contract="SPY261214C00600000"
        initialize(self.db,self.now)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def observe(self,now,*,positions=None,check_changes=None,record_changes=None):
        positions=[] if positions is None else positions
        check=dict(provenance="synthetic",observed_at=now.isoformat(),
                   journal_account_matched=True,positive_usd_equity=True,
                   order_authorized=False,gap=False,open_order_count=0,
                   position_count=len(positions),positions=positions)
        check.update(check_changes or {})
        quote=dict(symbol=self.contract,quote_time=int(now.timestamp()*1000),
                   received_at=now.isoformat(),delay_minutes=0,bid=".04",ask=".05",
                   bid_size=1,ask_size=1)
        record=dict(provenance="synthetic",mode="observation_only",order_authorized=False,
                    observed_at=now.isoformat(),delay_minutes=0,
                    prediction=dict(prediction_id="p"+now.isoformat(),predicted_at=now.isoformat(),
                                    decision="prediction",direction="up",symbols=["SPY"]),
                    jones=dict(id="j",symbol="SPY",received_at=(now-timedelta(seconds=1)).isoformat(),
                               timeframes=[dict(last_timestamp="2026-12-14T14:59:00+00:00",
                                                timeframe_minutes=1,bars=5,trend="up",last_close=600)]),
                    quotes=dict(session_check_passed=True,options={self.contract:quote}))
        record.update(record_changes or {})
        save(self.db,"positions",now,check)
        save(self.db,"forward",now,record)

    def run_bridge(self,now=None,**kwargs):
        return evaluate(self.db,now=now or self.now,provenance="synthetic",
                        estimated_round_trip_cost=".50",**kwargs)

    def test_persisted_entry_and_idempotency(self):
        self.observe(self.now)
        r=self.run_bridge()
        self.assertEqual(r["proposal"]["decision"]["action"],"enter")
        self.assertFalse(r["order_authorized"])
        self.assertEqual(self.run_bridge(),r)
        self.assertEqual(len(read(self.db,self.day,KIND)),1)

    def test_restart_prevents_duplicate_daily_entry(self):
        self.observe(self.now)
        self.run_bridge()
        self.db.close()
        self.db=sqlite3.connect(self.path)
        later=self.now+timedelta(seconds=10)
        self.observe(later)
        r=self.run_bridge(later)
        self.assertEqual(r["proposal"]["decision"]["action"],"do_nothing")
        self.assertIn("entry already recorded",r["proposal"]["decision"]["reason"])

    def test_open_order_blocks_entry(self):
        self.observe(self.now,check_changes={"open_order_count":1})
        r=self.run_bridge()
        self.assertFalse(r["position_coverage_verified"])
        self.assertEqual(r["proposal"]["decision"]["action"],"do_nothing")

    def test_stale_forward_record_is_not_reused(self):
        self.observe(self.now)
        self.assertIsNone(self.run_bridge(self.now+timedelta(seconds=6)))
        self.assertEqual(read(self.db,self.day,KIND),[])

    def test_mixed_provenance_rejected(self):
        self.observe(self.now,record_changes={"provenance":"paper_sandbox"})
        with self.assertRaises(ValueError):
            self.run_bridge()
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(read(self.db,self.day,KIND),[])

    def test_raw_position_not_authorized_for_exit(self):
        end=self.now+timedelta(minutes=15)
        self.observe(end,positions=[dict(contract_id=self.contract,reported_quantity="1")])
        r=self.run_bridge(end)
        self.assertFalse(r["position_coverage_verified"])
        self.assertEqual(r["proposal"]["decision"]["action"],"do_nothing")

    def test_independent_review_produces_exit_proposal(self):
        end=self.now+timedelta(minutes=15)
        self.observe(end,positions=[dict(contract_id=self.contract,reported_quantity="1")])
        position=dict(contract_id=self.contract,quantity=1,available_quantity=1,
                      ownership_verified=True,paper_only=True,strategy=VERSION,
                      entry_at=self.now.isoformat(),prediction_ids=["p"],jones_ids=["j"],
                      review_id="independent-review",reviewed_at=end.isoformat())
        r=self.run_bridge(end,position=position)
        self.assertTrue(r["position_coverage_verified"])
        self.assertEqual(r["proposal"]["decision"]["action"],"exit")
        self.assertFalse(r["proposal"]["order_authorized"])

if __name__=="__main__":
    unittest.main()
