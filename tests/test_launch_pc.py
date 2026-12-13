import io
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from midas_core import launch_pc as pc
from midas_core.launch_ledger import initialize, read, save, score, settle
from midas_core.launch_newsboy import deliver_once, summary, parts
from midas_core.telegram_alerts import TelegramAlerts


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 15, tzinfo=timezone.utc)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = sqlite3.connect(self.root/"journal.db")
        self.addCleanup(self.db.close)
        initialize(self.db, self.now)

    def point(self, at, price):
        stock = dict(symbol="SPY", received_at=at.isoformat(), quote_status="fresh",
                     delay_minutes=0, quote_time=int(at.timestamp()*1000), bid=price, ask=price+1)
        prediction = dict(prediction_id="same", rules_version="v", predicted_at=at.isoformat(),
                          decision="prediction", symbols=["SPY"], direction="up")
        decision = dict(id=at.isoformat(), timestamp=at.isoformat(), paper_only=True,
                        action="do_nothing", reason="test", rules_version="v")
        return dict(provenance="synthetic", decision=decision, prediction=prediction,
                    quotes=dict(underlying=stock, session_check_passed=True))

    def test_grades_and_private_report(self):
        end = self.now + timedelta(minutes=15)
        for at, price in [(self.now, 500), (end, 501)]:
            save(self.db, "forward", at, self.point(at, price))
        with self.assertRaises(ValueError):
            summary(self.db, end)
        text = summary(self.db, end, drill=True)
        self.assertIn("1/1", text)
        self.assertIn("reconciliation pending", text)
        saved = read(self.db, "2026-12-14", "daily")[0]["grades"]
        self.assertEqual(len(saved[0]["quote_ids"]), 2)
        self.assertEqual(saved[1]["direction_outcome"], "pending")
        self.assertNotEqual(saved[0]["predicted_at"], saved[1]["predicted_at"])
        def opener(request, timeout):
            self.assertEqual(json.loads(request.data), {"chat_id":"456", "text":text})
            return io.BytesIO(b'{"ok":true,"result":{"message_id":9,"chat":{"type":"private","id":456}}}')
        sender = TelegramAlerts("123:fake", "456", opener=opener)
        self.assertEqual(deliver_once(self.db, end, "daily", text, sender), "sent")
        again = Mock()
        self.assertEqual(deliver_once(self.db, end, "daily", text, again), "sent")
        again.send_newsboy.assert_not_called()

    def test_no_future_quote_or_delayed_price(self):
        end = self.now + timedelta(minutes=15)
        rows = [self.point(self.now, 500), self.point(end + timedelta(seconds=1), 501)]
        self.assertEqual(score(rows, end + timedelta(minutes=1))[0]["direction_outcome"], "pending")
        rows[1] = self.point(end, 501)
        rows[1]["quotes"]["underlying"]["delay_minutes"] = 15
        self.assertEqual(score(rows, end)[0]["direction_outcome"], "pending")

    def test_unknown_send_is_not_automatically_repeated(self):
        sender = Mock()
        sender.send_newsboy.side_effect = TimeoutError
        for _ in range(2):
            self.assertEqual(deliver_once(self.db, self.now, "daily", "test", sender), "unconfirmed")
        sender.send_newsboy.assert_called_once()

    def test_long_report_keeps_delivery_prefix_and_all_lines(self):
        header = "MIDAS NEWSBOY | TEST ONLY"
        body = [f"Trade {n} verified" for n in range(500)]
        chunks = parts("\n".join([header, *body]))
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(c.startswith(header) and len(c) <= 3900 for c in chunks))
        self.assertEqual([line for c in chunks for line in c.splitlines()[1:]], body)

    def test_missing_and_future_costs_cannot_supply_estimate(self):
        self.assertIsNone(pc.inputs(self.root, self.now))
        (self.root/"review-cost-2026-12-14.json").write_text(json.dumps(dict(
            session="2026-12-14", verified=True, verified_at="2026-12-14T16:00:00Z",
            source="test", round_trip_usd="0.50")))
        with self.assertRaises(ValueError):
            pc.inputs(self.root, self.now)

    def test_off_hours_no_network(self):
        with patch.object(pc, "clock", return_value=self.now - timedelta(days=1)), \
                patch.object(pc, "sandbox") as client, patch.object(pc, "notify") as notify:
            for mode in ("observe", "news", "daily"):
                self.assertEqual(pc.run(mode, self.db, self.root), 0)
            client.assert_not_called()
            notify.assert_not_called()

    def test_failed_feeds_still_record_abstention(self):
        with patch.object(pc, "clock", side_effect=[self.now+timedelta(milliseconds=i) for i in range(30)]), \
                patch.object(pc, "sandbox", side_effect=RuntimeError), \
                patch.object(pc, "fetch_bars", side_effect=RuntimeError), \
                patch.object(pc, "fetch_quotes", side_effect=RuntimeError), patch.object(pc, "notify") as alert:
            self.assertEqual(pc.run("observe", self.db, self.root), 1)
            alert.assert_called_once()
        row = read(self.db, "2026-12-14", "forward")[0]
        self.assertFalse(row["order_authorized"])
        self.assertEqual(row["decision"]["action"], "do_nothing")
        self.assertIn("unverified", row["decision"]["reason"])
        self.assertTrue(read(self.db, "2026-12-14", "ben"))

    def test_position_gap_and_unverified_costs(self):
        with patch.object(pc, "sandbox"), patch.object(pc,"inspect_account") as inspect:
            for minutes in (0, 3, 9):
                at = self.now - timedelta(minutes=30-minutes)
                inspect.return_value = dict(observed_at=at.isoformat(), position_count=0)
                self.assertEqual(pc.check_positions(self.db)["gap"], minutes == 9)
        self.assertIsNone(settle({"status":"legacy"}, "2026-12-14", {}))

    def test_daily_even_when_source_is_down(self):
        with patch.object(pc,"clock",return_value=self.now+timedelta(hours=8)), \
                patch.object(pc,"account_outcome",side_effect=RuntimeError), \
                patch.object(pc,"notify",return_value=True) as notify:
            self.assertEqual(pc.run("daily", self.db, self.root), 0)
            self.assertIn("No observation coverage", notify.call_args.args[-1])
