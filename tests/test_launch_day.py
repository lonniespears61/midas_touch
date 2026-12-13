"""Exercise the scheduled observer on invented data. No network or order handlers."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from midas_core import launch_pc as pc
from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.execution_mode import ExecutionMode
from midas_core.joe_baseline_decisions import VERSION
from midas_core.launch_newsboy import parts
from midas_core.launch_ledger import initialize, read
from midas_core.paper_quote_probe import probe


class DayTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.start = datetime(2026, 12, 14, 14, 30, tzinfo=timezone.utc)
        initialize(self.db, self.start)
        self.sender = Mock()
        self.sender.send_newsboy.return_value = True
        stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
        stack.enter_context(patch.object(pc.TelegramAlerts, "from_environment", return_value=self.sender))
        stack.enter_context(patch.object(pc, "sandbox", return_value=None))
        stack.enter_context(patch.object(pc, "account_outcome", return_value=None))
        for name in ("clock", "inspect_account", "fetch_bars", "fetch_quotes"):
            setattr(self, name, stack.enter_context(patch.object(pc, name)))

    def run_day(self, start, failure):
        story = dict(destination="Carnac", freshness_status="fresh", freshness_window_hours=12,
                     observed_at=start.isoformat(), published_at=start.isoformat(), observation_id=1,
                     story_id="synthetic", title="Federal Reserve rate cut", affected_symbols=["SPY"])
        (self.directory/"carnac_outbox.jsonl").write_text(json.dumps(story), encoding="utf-8")
        day = start.date().isoformat()
        cost = dict(session=day, verified=True, verified_at=start.isoformat(), source="fixture", round_trip_usd=".50")
        (self.directory/f"review-cost-{day}.json").write_text(json.dumps(cost))
        contract = f"SPY{start:%y%m%d}C00505000"
        suspension = AnomalySuspension(self.directory/"test.db")
        for i in range(130):
            at = start + timedelta(minutes=i*3, seconds=5)
            self.clock.return_value = at

            def quote(symbol):
                spot = 505 if i == 10 else 500
                bid = spot if symbol == "SPY" else 0.04
                return dict(symbol=symbol, price=str(spot), bid=str(bid), ask=str(bid+0.01),
                            bid_size=2, ask_size=2, quote_time=int(at.timestamp()*1000)-100, delay_minutes=0)

            held = failure != 10 and 11 <= i <= 15
            self.inspect_account.return_value = dict(observed_at=at.isoformat(), position_count=int(held),
                                                     journal_account_matched=True, positive_usd_equity=True,
                                                     positions=[dict(contract_id=contract,reported_quantity="1")] if held else [],
                                                     open_order_count=0, order_authorized=False)
            self.fetch_bars.return_value = dict(symbol="SPY", received_at=at.isoformat(), delay_minutes=0,
                bars=[dict(timestamp=(at.replace(second=0)-timedelta(minutes=5-j)).isoformat(),
                           open=500+j, close=501+j, low=499+j, high=502+j, volume=20) for j in range(5)])
            self.fetch_quotes.return_value = probe(lambda: [quote("SPY")],
                lambda symbols: [quote(s) for s in symbols.split(",")], lambda: at, exact_contracts=[contract])
            if i == failure:
                self.fetch_quotes.return_value = None
            def trusted():
                position = dict(contract_id=contract, quantity=1, available_quantity=1, ownership_verified=True,
                                reviewed_at=at.isoformat(), paper_only=True, review_id="test", strategy=VERSION,
                                entry_at=(start+timedelta(minutes=30,seconds=5)).isoformat(),
                                prediction_ids=["p"], jones_ids=["j"]) if held else None
                snapshot = dict(account="test", observed_at=at.isoformat(), equity="1000", committed="0",
                                daily_realized_pnl="0", fees=".25", ownership_verified=True, open_order_count=0,
                                positions=[dict(position,account="test")] if held else [],
                                capital_evidence=dict(authorized=100,uncommitted=100,buying_power=90,
                                                      held_risk=0,pending_risk=0,coverage_verified=True))
                return position, dict(suspension=suspension, read_snapshot=lambda:snapshot,
                    read_verified_account_mode=lambda _:ExecutionMode.PAPER,
                    read_quote=lambda k:dict(quote(k), received_at=at.isoformat()),
                    owned_quantity=lambda _:int(held), stopped=lambda:False)
            self.assertEqual(pc.run("observe", self.db, self.directory, trusted_review=trusted), int(held))
        for offset in (0, 1):
            self.clock.return_value = start + timedelta(hours=8, minutes=30, seconds=offset)
            self.assertEqual(pc.run("daily", self.db, self.directory), 0)
        day = start.date().isoformat()
        rows = read(self.db, day, "forward")
        self.assertEqual(len(rows), 130)
        self.assertEqual(len(read(self.db, day, "positions")), 130)
        self.assertEqual(len(read(self.db, day, "decision_review")), 130)
        self.assertTrue(all(r["order_authorized"] is False for r in rows))
        self.assertTrue(all(r["decision"]["action"] == "do_nothing" for r in rows))
        proposals = read(self.db, day, "joe_baseline_proposal")
        self.assertTrue(all(r["order_authorized"] is False for r in proposals))
        self.assertEqual(len(proposals), 130)
        risks = read(self.db, day, "joe_warren_review")
        self.assertTrue(all(r["order_authorized"] is False for r in risks))
        return [r["proposal"]["decision"]["action"] for r in proposals], read(self.db,day,"daily")[0], risks

    def test_two_days_with_quote_gap_and_missing_exit(self):
        actions, first, risks = self.run_day(self.start, 11)
        self.assertEqual(actions[10:16], ["enter", "hold", "hold", "hold", "hold", "exit"])
        self.assertEqual([r["action"] for r in risks], ["enter", "exit"])
        self.assertTrue(all(r["risk_approved"] for r in risks))
        self.assertEqual(first["learning"]["coverage"]["predictions_scored"], 123)
        self.assertEqual(first["learning"]["coverage"]["actual_trades"], 0)
        self.assertIn("enter 1", first["report"])
        actions, second, risks = self.run_day(self.start+timedelta(days=1), 15)
        self.assertEqual(actions[15], "do_nothing")
        self.assertIn("Exit bid missing", second["report"])
        self.assertEqual(second["learning"]["coverage"]["decisions"], 260)
        self.assertEqual(second["learning"]["coverage"]["hypothetical_unknown"], 260)
        self.assertTrue(second["learning"]["patterns"])
        self.assertFalse(second["learning"]["rule_changes_applied"])
        self.assertFalse(second["suggestions"]["rule_changes_applied"])
        expected = len(parts(first["report"])) + len(parts(second["report"])) + 2
        self.assertEqual(self.sender.send_newsboy.call_count, expected)

    def test_no_late_entry_when_entry_data_missing(self):
        actions, daily, risks = self.run_day(self.start, 10)
        self.assertEqual(set(actions), {"do_nothing"})
        self.assertEqual(risks, [])
        self.assertEqual(daily["financial_status"], "provisional")
