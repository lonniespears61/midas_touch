import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from midas_core import session_operations as ops


class SessionTests(unittest.TestCase):
    now = datetime(2026, 12, 14, 9, 31, 8, tzinfo=ops.ET)

    def test_schedule(self):
        at = self.now
        self.assertTrue(ops.due("morning", at))
        for other in (at.replace(day=13), at.replace(day=15), at.replace(minute=30), at.replace(hour=16)):
            self.assertFalse(ops.due("morning", other))
        self.assertFalse(ops.due("close", at.replace(hour=13)))
        self.assertTrue(ops.due("close", at.replace(hour=16, minute=5)))
        self.assertTrue(ops.due("close", at.replace(day=24, hour=13, minute=5)))
        self.assertFalse(ops.due("close", at.replace(day=25, hour=16)))

    def test_quote_evidence(self):
        def row(symbol):
            return dict(symbol=symbol, bid=1, ask=2, bid_size=2, ask_size=1, delay_minutes=0,
                        quote_time=int(self.now.timestamp()*1000))
        call, put = ("SPY261214"+side+"00500000" for side in "CP")
        packet = dict(underlying=row("SPY"), options={call:row(call), put:row(put)},
                      source="Webull PaperTrade sandbox", missing=[], order_authorized=False,
                      session_check_passed=True, all_quotes_fresh_at_receipt=True)
        self.assertTrue(ops.quotes_ok(packet, self.now))
        self.assertFalse(ops.quotes_ok(packet, self.now + timedelta(seconds=6)))
        for change in (dict(delay_minutes=15), dict(bid_size=None), dict(symbol=put), dict(ask=0)):
            packet["options"][call] = row(call) | change
            self.assertFalse(ops.quotes_ok(packet, self.now))

    def test_no_automatic_release_or_duplicate_after_restart(self):
        for healthy, sent in [(True, True), (False, False)]:
            sender = Mock()
            sender.send_newsboy.return_value = sent
            result = dict(operational=healthy, account=healthy, observer=healthy, journal=None,
                          quotes=healthy, order_authorized=False)
            with tempfile.TemporaryDirectory() as tmp, patch.object(ops.pc, "clock", return_value=self.now), \
                    patch.object(ops.TelegramAlerts, "from_environment", return_value=sender), \
                    patch.object(ops, "assess", return_value=result) as assess:
                self.assertEqual(ops.report("morning", Path(tmp)), "dry_run")
                assess.assert_not_called()
                for _ in range(2):
                    self.assertEqual(ops.report("morning", Path(tmp), send=True),
                                     "sent" if sent else "unconfirmed")
                sender.send_newsboy.assert_called_once()
                msg = sender.send_newsboy.call_args.args[0]
                self.assertIn("NOT PERMITTED", msg)
                self.assertIn(("GREEN" if healthy else "RED") + " | Paper observation", msg)

    def test_unavailable_readers_still_produce_negative_report(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ops, "account", side_effect=OSError), \
                patch.object(ops.pc, "sandbox", side_effect=OSError), \
                patch.object(ops.pc, "fetch_quotes", side_effect=OSError):
            result = ops.assess("morning", Path(tmp))
            self.assertFalse(result["order_authorized"])
            self.assertFalse(result["operational"])
            self.assertIn("NOT PERMITTED", ops.message("morning", result, self.now))

    def test_copy_only_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp)/"paper.sqlite"
            with closing(sqlite3.connect(journal)) as db:
                db.execute("CREATE TABLE example(id INTEGER)")
            original = journal.read_bytes()
            adapter = Mock()
            broker = adapter.WebullPaperOrders.return_value
            broker.reconcile_submissions.return_value = [dict(resolved=False)]
            inv = dict(claim_count=2, incomplete_lineage=["a", "b"], unresolved=["a"])
            with patch.object(ops.pc, "matched_account", return_value="fixture"), \
                    patch.object(ops, "import_module", return_value=adapter), \
                    patch.object(ops, "fill_inventory", return_value=inv):
                report = ops.audit(journal, Mock())
            self.assertEqual(report, dict(claims=2, incomplete=2, unresolved=1, status_errors=1))
            staged = adapter.WebullPaperOrders.call_args.args[1]
            self.assertNotEqual(staged, journal)
            self.assertFalse(staged.exists())
            self.assertEqual(journal.read_bytes(), original)
            broker.submit.assert_not_called()
            broker.cancel.assert_not_called()
