import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from midas_core import launch_pc as pc
from midas_core import runtime_watchdog as runtime
from midas_core.launch_ledger import initialize, save
from midas_core.report_parts import parts
from midas_core.session_calendar import ET


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "launch.sqlite3"
        self.monitor = self.root / "paper.sqlite3"
        self.db = sqlite3.connect(self.path)
        self.paper = sqlite3.connect(self.monitor)
        for db in (self.db, self.paper):
            self.addCleanup(db.close)
            db.execute("PRAGMA synchronous=OFF")
        self.at = datetime(2026, 12, 14, 9, 30, 5, tzinfo=ET)
        initialize(self.db, self.at)
        self.paper.execute("CREATE TABLE paper_checks(id INTEGER PRIMARY KEY, report TEXT)")
        self.account = dict(journal_account_matched=True, positive_usd_equity=True,
                            position_count=0, positions=[], open_order_count=0, order_authorized=False)

    def poll(self, at, **change):
        row = dict(observed_at=at.isoformat(), environment="Webull PaperTrade sandbox",
                   open_order_count=0, position_count=0)
        with self.paper:
            self.paper.execute("INSERT INTO paper_checks(report) VALUES(?)", (json.dumps(row | change),))

    def preflight(self):
        at = self.at.replace(hour=8)
        save(self.db, "startup", at, dict(configuration_present=True, order_authorized=False))
        save(self.db, "preflight", at, self.account)
        save(self.db, "inventory", at, dict(status="legacy"))

    def state(self, now, task="ready"):
        return runtime.assessment(self.path, self.monitor, now, task)

    def test_nights_weekends_holidays_and_missing_monitor(self):
        for t in (self.at.replace(hour=1), self.at.replace(day=13), self.at.replace(day=25, hour=7)):
            self.poll(t)
            self.assertEqual(self.state(t), "ok")
            self.assertEqual(self.state(t+timedelta(seconds=361)), "fail")
            self.assertEqual(self.state(t-timedelta(seconds=1)), "fail")
        t = self.at.replace(day=25)
        self.poll(t)
        self.assertEqual(self.state(t), "fail")
        save(self.db, "startup", t, dict(configuration_present=True, order_authorized=False))
        self.assertEqual(self.state(t), "ok")

    def test_read_error_holdings_and_disabled_tasks(self):
        t = self.at.replace(day=13)
        for bad in ({"failed_read":"account"}, {"environment":"other"}, {"position_count":1},
                    {"open_order_count":True}):
            self.poll(t, **bad)
            self.assertEqual(self.state(t), "fail")
        self.poll(t)
        self.assertEqual(self.state(t, "failed"), "fail")
        self.assertEqual(self.state(t, "garbage"), "fail")

    def test_preflight_and_news_deadlines(self):
        t = self.at.replace(hour=8, minute=34)
        self.poll(t)
        self.assertEqual(self.state(t), "fail")
        self.preflight()
        self.assertEqual(self.state(t), "ok")
        t = t.replace(hour=9, minute=5)
        self.poll(t)
        self.assertEqual(self.state(t), "fail")
        save(self.db, "news", t, [{"state":"ok"}])
        self.assertEqual(self.state(t), "ok")
        later = t+timedelta(minutes=10)
        self.poll(later)
        self.assertEqual(self.state(later), "fail")
        save(self.db, "news", later, [{"state":"error"}])
        self.assertEqual(self.state(later), "fail")

    def test_pinned_observer_cycle_and_stall(self):
        self.preflight()
        at = self.at
        self.poll(at)
        save(self.db, "news", at, [{"state":"ok"}])
        (self.root/"carnac_outbox.jsonl").write_text("")
        quote = dict(source="Webull PaperTrade sandbox", observed_at=at.isoformat(),
                     session_check_passed=True, all_quotes_fresh_at_receipt=True, order_authorized=False)
        with patch.object(pc, "clock", return_value=at), patch.object(pc, "sandbox"), \
                patch.object(pc, "inspect_account", return_value=dict(self.account, observed_at=at.isoformat())), \
                patch.object(pc, "fetch_quotes", return_value=quote), \
                patch.object(pc, "fetch_bars", return_value={"delay_minutes":0}):
            self.assertEqual(pc.run("observe", self.db, self.root), 0)
        later = at+timedelta(seconds=40)
        before = self.path.read_bytes()
        self.assertEqual(self.state(later), "ok")
        self.assertEqual(self.state(at+timedelta(seconds=211)), "fail")
        self.assertEqual(before, self.path.read_bytes())
        with self.db:
            self.db.execute("DELETE FROM launch WHERE kind='decision_review'")
        self.assertEqual(self.state(later), "fail")

    def test_close_and_split_daily_receipts(self):
        self.preflight()
        close = self.at.replace(hour=16, minute=0)
        self.poll(close)
        self.assertEqual(self.state(close), "pending")
        self.assertEqual(self.state(close+timedelta(seconds=40)), "fail")
        save(self.db, "positions", close, dict(self.account, observed_at=close.isoformat(), gap=False))
        self.assertEqual(self.state(close+timedelta(seconds=40)), "ok")
        daily = close.replace(hour=18)
        now = daily+timedelta(minutes=5)
        self.poll(now)
        save(self.db, "inventory", daily, {"status":"legacy"})
        report = "Newsboy\n" + "a"*4100
        save(self.db, "daily", daily, {"report":report})
        for i, part in enumerate(parts(report)):
            self.assertEqual(self.state(now), "fail")
            with self.db:
                self.db.execute("INSERT INTO newsboy VALUES(?,?,?,?,?)",
                                (str(now.date()), "daily" if not i else f"daily-{i+1}",
                                 part, "sent", daily.isoformat()))
        self.assertEqual(self.state(now), "ok")

    def test_short_session_close(self):
        self.at = self.at.replace(day=24)
        self.preflight()
        at = self.at.replace(hour=13, minute=1)
        self.poll(at)
        self.assertEqual(self.state(at), "fail")
        save(self.db, "positions", at, dict(self.account, observed_at=at.isoformat(), gap=False))
        self.assertEqual(self.state(at), "ok")

    @patch.object(runtime, "deliver", side_effect=lambda result: result)
    def test_guard_immediate_once_and_no_green(self, send):
        self.poll(self.at)

        def frames():
            yield "observing"
            send.assert_not_called()
            save(self.db, "failure", self.at, {"stage":"positions"})
            yield "observing"
            send.assert_called_once_with("fail")
            yield "failed"

        self.assertEqual(runtime.check(self.path, self.monitor, frames(), guard=True,
                                       send=True, clock=lambda: self.at), "fail")
        send.assert_called_once_with("fail")

    @patch.object(runtime, "deliver")
    def test_dry_run_and_guard_never_sends_success(self, send):
        at = self.at.replace(day=13)
        self.poll(at)
        for guard, expected in ((True, "watching"), (False, "ok")):
            self.assertEqual(runtime.check(self.path, self.monitor, ["ready"], guard=guard,
                                           send=guard, clock=lambda: at), expected)
        self.assertEqual(runtime.check(self.path, self.monitor, [], clock=lambda: at), "fail")
        send.assert_not_called()
