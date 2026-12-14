import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from midas_core.broker_readiness_sources import BrokerReadinessSources


class BrokerReadinessTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 15, tzinfo=timezone.utc)
        self.symbol = "SPY261214C00500000"
        self.decision = dict(id="d", paper_account_id="paper", paper_only=True,
                             origin="forward_paper", timestamp=self.now.isoformat(),
                             action="enter", quantity=1, contract_id=self.symbol,
                             limit_price="0.10")
        self.snap = dict(account="paper", equity="100", committed="0",
                         daily_realized_pnl="0", fees="0.10", positions=[],
                         ownership_verified=True, open_order_count=0,
                         observed_at=self.now.isoformat())
        self.stock = dict(symbol="SPY", delay_minutes=0, bid="500", ask="501",
                          received_at=self.now.isoformat(),
                          quote_time=int(self.now.timestamp()*1000))
        self.option = dict(self.stock, symbol=self.symbol, bid="0.09", ask="0.10",
                           bid_size=1, ask_size=1)
        for name in ("create_trade_client", "select_paper_account", "AccountSnapshotReader"):
            p = patch("midas_core.broker_readiness_sources."+name)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        self.select_paper_account.return_value = {"account_id":"paper"}
        self.AccountSnapshotReader.return_value.return_value = self.snap
        self.reader = BrokerReadinessSources("key", "secret", "paper", Mock(),
                                              lambda key: self.decision,
                                              clock=lambda: self.now)
        self.reader._quotes = Mock(return_value=(self.stock, self.option))

    def test_real_reader_interface_and_sources(self):
        self.assertEqual(set(self.reader.sources()), {"account_reconciled", "market_data_verified"})
        self.assertTrue(self.reader.account_reconciled("paper", "d")["passed"])
        self.assertTrue(self.reader.market_data_verified("paper", "d")["passed"])
        self.create_trade_client.assert_called_once_with("key", "secret")
        self.reader.snapshot.assert_called_once_with(None)
        self.reader._quotes.assert_called_once_with(self.symbol)

    def test_account_reconciliation_rejects_open_orders_or_bad_identity(self):
        original = self.snap.copy()
        for change in (dict(open_order_count=1), dict(open_order_count=False),
                       dict(ownership_verified=False), dict(account="other"),
                       dict(observed_at=(self.now-timedelta(seconds=6)).isoformat())):
            self.snap.update(original, **change)
            with self.assertRaises(ValueError):
                self.reader.account_reconciled("paper", "d")
        self.snap.update(original)
        self.select_paper_account.return_value = {"account_id":"other"}
        with self.assertRaises(ValueError):
            self.reader.account_reconciled("paper", "d")

    def test_market_rejects_delay_staleness_wrong_contract_and_size(self):
        original = self.option.copy()
        for change in (dict(delay_minutes=15), dict(quote_time=0),
                       dict(symbol="other"), dict(ask_size=0), dict(ask_size=None),
                       dict(ask_size=True), dict(ask="0.11")):
            self.option.update(original, **change)
            with self.assertRaises(ValueError):
                self.reader.market_data_verified("paper", "d")
        self.option.update(original)
        self.stock["delay_minutes"] = 15
        with self.assertRaises(ValueError):
            self.reader.market_data_verified("paper", "d")

    def test_exit_checks_bid_not_ask(self):
        self.decision.update(action="exit", limit_price="0.09")
        self.option["ask_size"] = 0
        self.assertTrue(self.reader.market_data_verified("paper", "d")["passed"])
        self.option["bid_size"] = 0
        with self.assertRaises(ValueError):
            self.reader.market_data_verified("paper", "d")

    def test_decision_identity_and_provenance(self):
        original = self.decision.copy()
        for change in (dict(id="other"), dict(paper_account_id="other"),
                       dict(paper_only=False), dict(origin="synthetic"),
                       dict(timestamp=(self.now-timedelta(seconds=6)).isoformat()),
                       dict(contract_id="SPY261215C00500000")):
            self.decision.update(original, **change)
            with self.assertRaises(ValueError):
                self.reader.market_data_verified("paper", "d")
        self.decision.update(original)
        with self.assertRaises(ValueError):
            self.reader.account_reconciled("other", "d")

    def test_quote_proof_preserves_oldest_event(self):
        self.stock["quote_time"] -= 2000
        proof = self.reader.market_data_verified("paper", "d")
        self.assertEqual(proof["observed_at"], (self.now-timedelta(seconds=2)).isoformat())

    def test_provider_failure_propagates(self):
        self.reader.snapshot.side_effect = OSError("unavailable")
        with self.assertRaises(OSError):
            self.reader.account_reconciled("paper", "d")
        self.reader._quotes.side_effect = OSError("unavailable")
        with self.assertRaises(OSError):
            self.reader.market_data_verified("paper", "d")


if __name__ == "__main__":
    unittest.main()
