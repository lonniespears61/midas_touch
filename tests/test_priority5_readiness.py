import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from midas_core.launch_ledger import initialize, save
from midas_core.priority5_readiness import inspect


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.now = datetime(2026,12,14,15,0,3,tzinfo=timezone.utc)
        initialize(self.db,self.now)

    def test_missing_evidence_never_authorizes(self):
        r=inspect(self.db,self.now)
        self.assertEqual(r["journal_reconciliation"],"unverified")
        self.assertFalse(r["priority5_accepted"])
        self.assertFalse(r["order_authorized"])

    def test_flat_account_does_not_clear_claim(self):
        save(self.db,"preflight",self.now,dict(journal_account_matched=True,
            positive_usd_equity=True,order_authorized=False,open_order_count=0,position_count=0))
        save(self.db,"inventory",self.now,dict(status="observed",unresolved=["claim"],
             incomplete_lineage=["claim","legacy"]))
        r=inspect(self.db,self.now)
        self.assertEqual(r["paper_account_preflight"],"observed")
        self.assertEqual(r["journal_reconciliation"],"blocked")
        self.assertEqual(r["unresolved_claims"],1)
        self.assertEqual(r["incomplete_chains"],2)
        self.assertFalse(r["order_authorized"])

    def test_legacy_not_clean(self):
        save(self.db,"inventory",self.now,dict(status="legacy",incomplete_lineage=2))
        self.assertEqual(inspect(self.db,self.now)["journal_reconciliation"],"blocked")

    def test_quote_ages_and_sizes(self):
        q=dict(quote_time=int(self.now.timestamp()*1000)-100,bid=".04",ask=".05",
               delay_minutes=0,bid_size=1,ask_size=2)
        save(self.db,"forward",self.now,dict(provenance="paper_sandbox",
             quotes=dict(session_check_passed=True,underlying=q,options={"c":q,"p":q})))
        self.assertEqual(inspect(self.db,self.now)["displayed_liquidity"],"observed")
        self.assertEqual(inspect(self.db,self.now+timedelta(seconds=6))["current_quote_freshness"],"blocked")

    def test_prior_day_never_reused(self):
        save(self.db,"inventory",self.now-timedelta(days=1),
             dict(status="observed",unresolved=[],incomplete_lineage=[]))
        self.assertEqual(inspect(self.db,self.now)["journal_reconciliation"],"unverified")

    def test_latest_position_check_and_report(self):
        save(self.db,"positions",self.now,dict(observed_at=self.now.isoformat(),gap=False))
        save(self.db,"daily",self.now,dict(financial_status="provisional"))
        r=inspect(self.db,self.now)
        self.assertEqual(r["latest_position_monitor"],"observed")
        self.assertEqual(r["daily_financial_status"],"provisional")
        self.assertFalse(r["priority5_accepted"])
        self.assertEqual(inspect(self.db,self.now+timedelta(seconds=301))["latest_position_monitor"],"blocked")


if __name__=="__main__":
    unittest.main()
