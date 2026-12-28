from datetime import timedelta
from decimal import Decimal
import unittest
from unittest.mock import Mock

from agents.agent_03_warren.risk import Warren
from midas_core.execution_mode import ExecutionMode
from midas_core.initial_decisions import decide_from_forecasts
from midas_core.verified_decision_context import VerifiedDecisionContext
from midas_core.webull_account_snapshot import AccountSnapshotReader,snapshot_id
from midas_core.prospective_outcome_ledger import _iso
from test_evidence_driven_decisions import scenario


class VerifiedContextTests(unittest.TestCase):
    def setup_case(self,kind="spy_0dte",held=0,quantity=1,**kwargs):
        qs,kw=scenario(kind,held=held,quantity=quantity,**kwargs)
        self.q,self.kw=qs[-1],kw
        self.now=kw["as_of"]
        self.account="fixture-paper"
        self.snapshot=dict(account=self.account,equity="500",committed="0",
                     daily_realized_pnl="0",fees=".25",positions=[],
                     ownership_verified=True,open_order_count=0,observed_at=_iso(self.now))
        if held:
            self.snapshot["positions"]=[dict(account=self.account,
                contract_id=self.q.contract.provider_id,
                instrument_identity=self.q.contract.instrument,
                quantity=held,available_quantity=held)]
        self.evidence=dict(trade_type=kind,rule=kw["rule"],admission=kw["admission"])
        self.bind()
        self.reader=Mock(side_effect=lambda key:self.snapshot)
        self.adapter=VerifiedDecisionContext(account=self.account,read_snapshot=self.reader,
                   read_evidence=lambda q,now:self.evidence,warren=Warren())
        return self

    def proof(self,**extra):
        return dict(account=self.account,snapshot_id=self.evidence["snapshot_id"],
                    verified=True,evidence_id="fixture-proof",observed_at=_iso(self.now),**extra)

    def bind(self,cash="100"):
        self.evidence["snapshot_id"]=snapshot_id(self.snapshot)
        self.evidence["account_mode"]=self.proof(mode=ExecutionMode.PAPER)
        self.evidence["funds"]=self.proof(currency="USD",available_funds=cash)

    def context(self):
        return self.adapter(self.q,self.now)

    def decision(self):
        return decide_from_forecasts(self.q,[self.kw["forecast"]],as_of=self.now,
                  provenance="synthetic",scope_id=self.kw["scope_id"],costs=self.kw["costs"],
                  max_gap=self.kw["max_gap"],exit_cutoff=self.kw["exit_cutoff"],
                  context=self.context())

    def test_existing_snapshot_reader_no_new_broker_read_and_buy(self):
        self.setup_case(values=[".04",".05",".06"])
        client=Mock()
        for method,payload in ((client.account_v2.get_account_balance,
                               dict(total_asset_currency="USD",total_net_liquidation_value="500")),
                               (client.account_v2.get_account_position,[]),
                               (client.order_v3.list_order_open,{"data":[]})):
            method.return_value=Mock(status_code=200,json=lambda v=payload:v)
        reconcile=dict(account=self.account,coverage_verified=True,unresolved_claims=[],
                       observed_at=_iso(self.now),positions=[],fees=".25",
                       daily_realized_pnl="0",committed="0")
        reader=AccountSnapshotReader(client,self.account,lambda *_:reconcile,lambda:self.now)
        self.snapshot=reader(None)
        self.bind()
        self.adapter=VerifiedDecisionContext(account=self.account,read_snapshot=reader,
                    read_evidence=lambda q,now:self.evidence,warren=Warren())
        result=self.decision()
        self.assertEqual(result["decision"]["action"],"BUY")
        self.assertEqual(Decimal(result["decision"]["entry_budget"]),Decimal("7.30"))
        self.assertEqual(result["context_evidence"]["budget_status"],"candidate_funded_and_risk_screened")
        self.assertFalse(result["order_authorized"])
        client.account_v2.get_account_balance.assert_called_once()
        client.account_v2.get_account_position.assert_called_once()
        client.order_v3.list_order_open.assert_called_once()

    def test_no_equity_as_cash_and_risk_rejected_independently(self):
        self.setup_case(values=[".04",".05",".06"])
        self.evidence.pop("funds")
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"NO TRADE")
        self.assertEqual(d["context_evidence"]["budget_status"],"available_funds_unverified")
        self.bind(cash="5")
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"NO TRADE")
        self.assertEqual(d["context_evidence"]["budget_status"],"insufficient_funds")
        self.snapshot["daily_realized_pnl"]="-5"
        self.bind()
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"NO TRADE")
        self.assertEqual(d["context_evidence"]["risk_screen_reason"],"projected_daily_loss_limit_exceeded")
        self.assertEqual(d["context_evidence"]["budget_status"],"risk_rejected")

    def test_fmp_exact_quantity_and_eligibility(self):
        self.setup_case("fmp",quantity=4)
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"BUY")
        self.assertEqual(d["decision"]["quantity"],4)
        self.evidence["admission"]=None
        self.assertEqual(self.decision()["decision"]["action"],"NO TRADE")

    def test_hold_and_sell_without_cash_independently_bound_profile(self):
        self.setup_case("buy_hold",held=5,delta="-.90",news=True)
        self.evidence.pop("funds")
        self.evidence["hold_state"]=self.proof(reference_id=self.q.evidence_id,
            instrument=self.q.contract.instrument,quantity=5,profile=self.kw["rule"]["profile"])
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"SELL")
        self.assertEqual(d["decision"]["quantity"],5)
        self.assertEqual(d["context_evidence"]["budget_status"],"holding_review_not_entry")
        self.evidence["hold_state"]["reference_id"]="wrong"
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"NO TRADE")
        self.assertTrue(d["review_required"])

    def test_unknown_stock_listing_is_not_flat(self):
        self.setup_case("buy_hold",held=5)
        del self.snapshot["positions"][0]["instrument_identity"]
        self.bind()
        d=self.decision()
        self.assertEqual(d["decision"]["action"],"NO TRADE")
        self.assertTrue(d["review_required"])
        self.assertEqual(d["context_evidence"]["status"],"stock_listing_identity_unverified")

    def test_bad_snapshot_mode_or_open_orders_and_stale_funds(self):
        self.setup_case(values=[".04",".05",".06"])
        self.evidence["account_mode"]["mode"]=ExecutionMode.LIVE
        self.assertTrue(self.decision()["review_required"])
        self.bind()
        self.snapshot["open_order_count"]=1
        self.bind()
        self.assertTrue(self.decision()["review_required"])
        self.snapshot["open_order_count"]=0
        self.bind()
        self.evidence["funds"]["observed_at"]=_iso(self.now-timedelta(seconds=6))
        self.assertEqual(self.decision()["decision"]["action"],"NO TRADE")
        self.bind()
        self.reader.side_effect=RuntimeError("reader unavailable")
        self.assertTrue(self.decision()["review_required"])

    def test_forecast_costs_below_verified_fees_no_buy(self):
        self.setup_case(values=[".04",".05",".06"])
        self.snapshot["fees"]="1"
        self.bind()
        d=self.decision()
        self.assertEqual(d["context_evidence"]["budget_status"],"forecast_costs_below_verified_fees")
        self.assertEqual(d["decision"]["action"],"NO TRADE")
