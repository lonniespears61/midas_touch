import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from midas_core import observer_watchdog as watch
from midas_core.launch_ledger import initialize, save


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "launch.sqlite3"
        self.at = datetime(2026, 12, 14, 9, 30, 5, tzinfo=watch.ET)
        self.start = self.at.replace(hour=8)
        with closing(sqlite3.connect(self.path)) as db:
            initialize(db, self.start)
        self.put("startup", self.start, configuration_present=True, order_authorized=False)
        self.account = dict(positive_usd_equity=True, journal_account_matched=True,
                            open_order_count=0, position_count=0, order_authorized=False)
        self.put("preflight", self.start, **self.account)
        self.put("inventory", self.start, status="legacy", incomplete_lineage=1)
        self.cycle(self.at)

    def put(self, kind, at, **row):
        with closing(sqlite3.connect(self.path)) as db:
            save(db, kind, at, row)

    def cycle(self, at, *, fresh=True, delay=0, provenance="paper_sandbox"):
        self.put("positions", at, observed_at=at.isoformat(), gap=False, **self.account)
        self.put("forward", at, observed_at=at.isoformat(), provenance=provenance,
                 decision={"action": "do_nothing"}, delay_minutes=delay,
                 order_authorized=False, mode="observation_only", market_error=None,
                 quotes=dict(order_authorized=False, observed_at=at.isoformat(),
                             all_quotes_fresh_at_receipt=fresh, session_check_passed=fresh))
        with closing(sqlite3.connect(self.path)) as db:
            save(db, "ben", at, [{"result": "pending"}])

    def test_crash_stale_and_recovery_without_writes(self):
        original = self.path.read_bytes()
        self.assertEqual(watch.run(self.path, self.at), "ok")
        self.assertEqual(watch.run(self.path, self.at + timedelta(seconds=211)), "fail")
        self.assertEqual(original, self.path.read_bytes())
        later = self.at + timedelta(minutes=4)
        self.cycle(later)
        self.assertEqual(watch.run(self.path, later), "ok")

    def test_failure_and_clean_cycle(self):
        self.put("failure", self.at + timedelta(seconds=5), stage="quotes")
        self.assertEqual(watch.run(self.path, self.at + timedelta(minutes=1)), "fail")
        later = self.at + timedelta(minutes=3)
        self.cycle(later)
        self.assertEqual(watch.run(self.path, later), "ok")

    def test_incomplete_cycle(self):
        at = self.at + timedelta(minutes=3)
        self.put("positions", at, observed_at=at.isoformat(), gap=False, **self.account)
        self.assertEqual(watch.run(self.path, at), "fail")

    def test_bad_quotes_and_replay(self):
        for i, kwargs in enumerate([dict(fresh=False), dict(provenance="synthetic"), dict(delay=15)], 1):
            at = self.at + timedelta(minutes=i)
            self.cycle(at, **kwargs)
            self.assertEqual(watch.run(self.path, at), "fail")

    def test_missing_future_wrong_session(self):
        missing = self.path.parent / "absent"
        self.assertEqual(watch.run(missing, self.at), "fail")
        self.assertFalse(missing.exists())
        self.assertEqual(watch.run(self.path, self.at - timedelta(seconds=1)), "fail")
        self.assertEqual(watch.run(self.path, self.at + timedelta(days=1)), "fail")

    def test_preopen_and_unexpected_position(self):
        self.assertEqual(watch.run(self.path, self.at.replace(minute=10)), "ok")
        self.account["position_count"] = 1
        later = self.at + timedelta(minutes=3)
        self.cycle(later)
        self.assertEqual(watch.run(self.path, later), "fail")

    @patch.object(watch, "ping")
    def test_weekend_after_hours_and_dry_run(self, ping):
        for t in [self.at - timedelta(days=1), self.at.replace(hour=16)]:
            self.assertEqual(watch.run(self.path, t, send=True), "idle")
        watch.run(self.path, self.at)
        ping.assert_not_called()

    def test_holiday_requires_startup(self):
        holiday = self.at.replace(day=25)
        self.assertEqual(watch.run(self.path, holiday), "fail")
        self.put("startup", holiday.replace(hour=8), configuration_present=True, order_authorized=False)
        self.assertEqual(watch.run(self.path, holiday), "ok")

    @patch.object(watch.http.client, "HTTPSConnection")
    @patch.dict(os.environ, {"MIDAS_HEALTHCHECKS_URL": "https://hc-ping.com/" + "a"*8 + "-bbbb-cccc-dddd-" + "e"*12})
    def test_network_timeout_failure_and_recovery(self, https):
        client = https.return_value
        client.request.side_effect = TimeoutError()
        self.assertEqual(watch.run(self.path, self.at, send=True), "delivery_failed")
        https.assert_called_once_with("hc-ping.com", timeout=4)
        client.request.side_effect = None
        response = client.getresponse.return_value.__enter__.return_value
        response.status = 200
        for bad in (b"OK (not found)", b"OK (rate limited)", b""):
            response.read.return_value = bad
            self.assertEqual(watch.run(self.path, self.at, send=True), "delivery_failed")
        response.read.return_value = b"OK"
        self.assertEqual(watch.run(self.path, self.at + timedelta(minutes=4), send=True), "fail")
        self.assertTrue(client.request.call_args.args[1].endswith("/fail"))
        self.assertEqual(watch.run(self.path, self.at, send=True), "ok")
        self.assertFalse(client.request.call_args.args[1].endswith("/fail"))
        response.status = 302
        self.assertEqual(watch.run(self.path, self.at, send=True), "delivery_failed")

    @patch.object(watch.http.client, "HTTPSConnection")
    def test_no_arbitrary_hosts(self, https):
        for bad in ("", "http://hc-ping.com/x", "https://hc-ping.com@invalid.example/"):
            self.assertFalse(watch.ping(bad, "ok"))
        https.assert_not_called()
