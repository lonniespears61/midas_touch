"""Offline comparison only. No external journal, broker or operator inputs."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch

from midas_core.event_worker import Handler
from midas_core.orchestrator import PaperOrchestrator
from midas_core.paper_runtime import run_cycle
from midas_core.paper_session import replay


adapter = import_module("agents.06-barry.webull_paper_orders")
FIXTURE = Path(__file__).with_name("fixtures") / "paper_sessions.json"
NOW = datetime(2026, 12, 14, 15, tzinfo=timezone.utc)


class IsolatedRehearsal(unittest.TestCase):
    def exercise(self, claims, *, open_order=False, stale_exit=False):
        account = "fictional-account"
        key = hashlib.sha256(account.encode()).hexdigest()
        reports = []
        packet = json.loads(FIXTURE.read_text(encoding="utf-8"))
        if stale_exit:
            packet["sessions"][0]["quotes"][1]["delay_minutes"] = 15

        def detail(account_id, client_id):
            if client_id != "nov19":
                return Mock(status_code=417)
            item = dict(client_order_id=client_id, order_id="fictional-cancel",
                        status="CANCELLED", quantity="1", filled_quantity="0")
            return Mock(status_code=200, json=lambda: {"orders": [item]})

        with tempfile.TemporaryDirectory() as tmp, patch.object(adapter, "create_trade_client") as make, \
                patch("socket.socket.connect", side_effect=AssertionError("Offline only")) as connect:
            journal = Path(tmp) / "claims.db"
            events = Path(tmp) / "events.db"
            sdk = make.return_value.order_v3
            sdk.get_order_detail.side_effect = detail
            rows = [{"orders": [{}]}] if open_order else []
            sdk.list_order_open.return_value = Mock(status_code=200, json=lambda: {"data": rows})
            broker = adapter.WebullPaperOrders(account, journal)
            with closing(sqlite3.connect(journal)) as db, db:
                db.executemany("INSERT INTO webull_paper_submissions VALUES (?,?,?,?)",
                               [(key, tag, "mock-" + tag, tag) for tag in claims])
            results = []
            for _ in range(2):
                with PaperOrchestrator(events) as queue:
                    queue.enqueue("same-replay", "analysis", {})
                    handlers = {"analysis": Handler(lambda event: reports.append(replay(packet)))}
                    results.append(run_cycle(queue, broker, lambda: [], handlers, NOW))
            with closing(sqlite3.connect(journal)) as db:
                states = dict(db.execute("SELECT order_id,state FROM paper_submission_state"))
                self.assertEqual(states.pop("nov19"), "terminal")
                self.assertEqual(states, {k: "uncertain" for k in claims if k != "nov19"})
                self.assertEqual(db.execute("SELECT count(*) FROM paper_claim_resolution").fetchone()[0], 0)
            sdk.place_order.assert_not_called()
            sdk.cancel_order.assert_not_called()
            connect.assert_not_called()
            return results, reports

    def test_uncertain_nov18_stays_blocked_after_restart(self):
        results, reports = self.exercise(["nov18", "nov19"])
        self.assertEqual([r["status"] for r in results], ["blocked_reconciliation"] * 2)
        self.assertEqual(reports, [])

    def test_independent_journal_runs_replay_once_after_restart(self):
        results, reports = self.exercise(["nov19"])
        self.assertEqual([r["processed"] for r in results], ["complete", None])
        self.assertEqual(len(reports), 1)
        traded, idle = reports[0]["sessions"]
        self.assertEqual(len(traded["orders"]), 2)
        self.assertEqual(traded["financials"]["true_net_profit"], 11.70)
        self.assertEqual(idle["orders"], [])
        self.assertEqual(idle["financials"]["true_net_profit"], -1)

    def test_new_unknown_or_open_order_still_blocks(self):
        for claims, opened, status in [
                (["nov19", "new"], False, "blocked_reconciliation"),
                (["nov19"], True, "blocked_open_orders")]:
            with self.subTest(status=status):
                results, reports = self.exercise(claims, open_order=opened)
                self.assertEqual([r["status"] for r in results], [status] * 2)
                self.assertEqual(reports, [])

    def test_delayed_exit_still_withholds_performance(self):
        _, reports = self.exercise(["nov19"], stale_exit=True)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["unresolved_exits"], 1)
        self.assertIsNone(reports[0]["mean_meets_10"])
