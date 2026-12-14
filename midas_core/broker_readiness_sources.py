"""Read-only broker evidence for the supervised paper readiness adapter."""
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from midas_core.approved_paper_execution import fresh, snapshot_id
from midas_core.option_quotes import quote_status
from midas_core.session_calendar import ET, in_core_session
from midas_core.webull_account_snapshot import AccountSnapshotReader
from midas_core.webull_paper import create_trade_client, select_paper_account, paper_request
from midas_core.paper_quote_probe import status


class BrokerReadinessSources:
    """Use sandbox reads, not observer reports or submitted approval flags.

    Reconciliation and decision lookup remain explicitly trusted local inputs.
    This supplies only account_reconciled and market_data_verified, never
    option permission, capital approval, or other independent requirements.
    """
    def __init__(self, app_key, app_secret, account, reconcile, read_decision,
                 *, clock=lambda: datetime.now(timezone.utc)):
        if not isinstance(account, str) or not account.strip():
            raise ValueError("Explicit sandbox account required")
        self.client = create_trade_client(app_key, app_secret)
        self.account = account
        self.clock = clock
        self.read_decision = read_decision
        self.snapshot = AccountSnapshotReader(self.client, account, reconcile, clock)
        self._verify_account(account)

    def _verify_account(self, account):
        if account != self.account:
            raise ValueError("Sandbox account mismatch")
        if select_paper_account(self.client, account).get("account_id") != account:
            raise ValueError("Sandbox account not verified")

    def _decision(self, account, key):
        if account != self.account or not isinstance(key, str) or not key.strip():
            raise ValueError("Invalid account or decision")
        row = self.read_decision(key)
        if (type(row) is not dict or row.get("id") != key
                or row.get("paper_account_id") != account
                or row.get("paper_only") is not True
                or row.get("origin") != "forward_paper"):
            raise ValueError("Unverified paper decision")
        fresh(row["timestamp"], self.clock())
        return row

    @staticmethod
    def _proof(gate, account, key, stamp, evidence_id):
        return dict(gate=gate, account=account, decision_id=key, paper_only=True,
                    passed=True, observed_at=stamp, evidence_id=evidence_id)

    def account_reconciled(self, account, key):
        self._decision(account, key)
        start = self.clock()
        self._verify_account(account)
        snap = self.snapshot(None)
        now = self.clock()
        observed = min(fresh(start.isoformat(), now), fresh(snap["observed_at"], now))
        if (snap["account"] != account or snap["ownership_verified"] is not True
                or type(snap["open_order_count"]) is not int
                or snap["open_order_count"] != 0):
            raise ValueError("Account reconciliation incomplete")
        return self._proof("account_reconciled", account, key, observed.isoformat(),
                           snapshot_id(snap))

    def _quotes(self, symbol):
        from webull.data.quotes.market_data import MarketData
        from webull.data.quotes.option_market_data import OptionMarketData
        api = self.client.account_v2.client
        stocks = paper_request("stock snapshot", MarketData(api).get_snapshot, "SPY", "US_ETF")
        stock_at = self.clock()
        options = paper_request("option snapshot", OptionMarketData(api).get_option_snapshot,
                                symbol, "US_OPTION")
        option_at = self.clock()
        if (not isinstance(stocks, list) or len(stocks) != 1
                or stocks[0].get("symbol") != "SPY"
                or not isinstance(options, list) or len(options) != 1
                or options[0].get("symbol") != symbol):
            raise ValueError("Missing exact broker quotes")
        return status(stocks[0], stock_at), status(options[0], option_at)

    def market_data_verified(self, account, key):
        row = self._decision(account, key)
        start = self.clock()
        symbol = row["contract_id"].replace(" ", "")
        if not re.fullmatch(rf"SPY{start.astimezone(ET):%y%m%d}[CP][0-9]{{8}}", symbol):
            raise ValueError("Expected same-day SPY contract")
        action, quantity = row["action"], row["quantity"]
        if action not in ("enter", "exit") or type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid paper order intent")
        stock, option = self._quotes(symbol)
        now = self.clock()
        times = [fresh(start.isoformat(), now)]
        for quote, expected in ((stock, "SPY"), (option, symbol)):
            if (quote["symbol"] != expected
                    or quote_status(quote, int(now.timestamp()*1000)) != "fresh"):
                raise ValueError("Invalid or delayed broker quote")
            receipt = fresh(quote["received_at"], now)
            event = datetime.fromtimestamp(quote["quote_time"]/1000, timezone.utc)
            if event > receipt or not in_core_session(event) or not in_core_session(receipt):
                raise ValueError("Quote outside verified session")
            times.extend((receipt, event))
        side = "ask" if action == "enter" else "bid"
        size = option.get(side+"_size")
        if type(size) is not int or size < quantity:
            raise ValueError("Insufficient displayed option liquidity")
        limit = Decimal(str(row["limit_price"]))
        executable = Decimal(str(option[side]))
        if (not limit.is_finite() or limit <= 0
                or (action == "enter" and limit < executable)
                or (action == "exit" and limit > executable)):
            raise ValueError("Limit not executable at verified quote")
        if not in_core_session(now):
            raise ValueError("Outside verified core session")
        digest = hashlib.sha256(json.dumps([stock, option], sort_keys=True,
                                           allow_nan=False, default=str).encode()).hexdigest()
        return self._proof("market_data_verified", account, key, min(times).isoformat(), digest)

    def sources(self):
        return {"account_reconciled": self.account_reconciled,
                "market_data_verified": self.market_data_verified}
