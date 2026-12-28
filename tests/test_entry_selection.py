from decimal import Decimal
import unittest

from agents.agent_03_warren.risk import Warren
from midas_core.entry_selection import compare_entry_alternatives
from midas_core.execution_mode import ExecutionMode
from midas_core.prospective_outcome_ledger import _iso
from midas_core.trade_opportunity import EquityInstrument
from midas_core.verified_decision_context import VerifiedDecisionContext
from midas_core.webull_account_snapshot import snapshot_id
from test_evidence_driven_decisions import scenario
from test_initial_decisions import STOCK,quotes,admission


class EntrySelectionTests(unittest.TestCase):
    def setUp(self):
        _,kw=scenario("fmp")
        self.now=kw["as_of"]
        self.account="fixture-paper"
        self.snapshot=dict(account=self.account,equity="500",committed="0",
                           daily_realized_pnl="0",fees=".25",positions=[],
                           ownership_verified=True,open_order_count=0,
                           observed_at=_iso(self.now))
        self.cash="100"

    def candidate(self,kind="fmp",quantity=1,net="2",*,instrument=None,
                  held=0,delta="1",window=5,values=None,snapshot=None):
        qs,kw=scenario(kind,quantity=quantity,net=net,held=held,delta=delta,values=values)
        if instrument is not None:
            qs=quotes(instrument,values or ["2.10","2.20","2.30"])
            q=qs[-1]
            kw["rule"]["instrument"]=q.contract.instrument
            kw["rule"]["profile"]["instrument"]=q.contract.instrument
            kw["forecast"]["profile"]["instrument"]=q.contract.instrument
            kw["forecast"]["reference"]=q.record()
            kw["admission"]=admission(q)
        q=qs[-1]
        key=q.contract.provider_id+"-"+kind+"-"+str(quantity)+"-"+str(window)
        for p in (kw["rule"]["profile"],kw["forecast"]["profile"]):
            p.update(version="fixture-empirical.v1",window=window)
        kw["rule"]["rule_id"]="rule-"+key
        kw["forecast"]["forecast_id"]="forecast-"+key
        snapshot=self.snapshot if snapshot is None else snapshot
        sid=snapshot_id(snapshot)
        def proof(**extra):
            return dict(account=self.account,snapshot_id=sid,verified=True,
                        evidence_id="fixture-proof",observed_at=_iso(self.now),**extra)
        evidence=dict(trade_type=kind,snapshot_id=sid,rule=kw["rule"],
                      admission=kw["admission"],
                      account_mode=proof(mode=ExecutionMode.PAPER),
                      funds=proof(currency="USD",available_funds=self.cash))
        if held:
            evidence["hold_state"]=proof(reference_id=q.evidence_id,
                      instrument=q.contract.instrument,quantity=held,
                      profile=kw["rule"]["profile"])
        adapter=VerifiedDecisionContext(account=self.account,
                    read_snapshot=lambda key:snapshot,read_evidence=lambda *_:evidence,
                    warren=Warren())
        return dict(reference=q,forecasts=[kw["forecast"]],context=adapter(q,self.now),
                    costs=kw["costs"],scope_id=kw["scope_id"],
                    max_gap=kw["max_gap"],exit_cutoff=kw["exit_cutoff"])

    def compare(self,*candidates):
        return compare_entry_alternatives(candidates,as_of=self.now,provenance="synthetic")

    def test_compare_exact_sizes_with_existing_warren_screen(self):
        smaller=self.candidate(quantity=2,net="3")
        larger=self.candidate(quantity=4,net="5")
        too_large=self.candidate(quantity=5,net="8")
        r=self.compare(smaller,larger,too_large)
        self.assertEqual(r["status"],"next_entry_selected")
        self.assertEqual(r["selected"]["quantity"],4)
        self.assertEqual(Decimal(r["selected"]["expected_net"]),5)
        self.assertEqual(len(r["ranked_candidate_ids"]),2)
        rejected=next(c for c in r["candidates"] if c["quantity"]==5)
        self.assertFalse(rejected["eligible"])
        self.assertEqual(rejected["evaluation"]["context_evidence"]["risk_screen_reason"],
                         "projected_daily_loss_limit_exceeded")
        self.assertFalse(r["order_authorized"])
        self.assertFalse(r["selected"]["order_authorized"])
        self.assertEqual(r,self.compare(too_large,smaller,larger,smaller))

    def test_probability_precedes_expected_net(self):
        a=self.candidate(quantity=2,net="2")
        b=self.candidate(quantity=4,net="5")
        a["forecasts"][0]["estimate"]["probabilities"]["profit"]=".9"
        b["forecasts"][0]["estimate"]["probabilities"]["profit"]=".8"
        result=self.compare(a,b)
        self.assertEqual(result["selected"]["quantity"],2)
        self.assertEqual(Decimal(result["selected"]["probability_net_profit"]),Decimal(".9"))
        self.assertFalse(result["order_authorized"])
        # Exact net and exposure ties must still prefer the higher probability.
        other=EquityInstrument("XYZ","US_STOCK","fixture-other")
        c=self.candidate(quantity=2,net="2",instrument=other)
        c["forecasts"][0]["estimate"]["probabilities"]["profit"]=".8"
        self.assertEqual(self.compare(a,c)["selected"]["quantity"],2)
        self.assertEqual(Decimal(self.compare(a,c)["selected"]["probability_net_profit"]),Decimal(".9"))

    def test_duration_breaks_probability_and_net_tie_before_exposure(self):
        slow=self.candidate(quantity=2,net="4")
        fast=self.candidate(quantity=4,net="4")
        slow["forecasts"][0]["estimate"]["expected_holding_seconds"]="600"
        fast["forecasts"][0]["estimate"]["expected_holding_seconds"]="120"
        r=self.compare(slow,fast)
        self.assertEqual(r["selected"]["quantity"],4)
        self.assertEqual(r["selected"]["expected_holding_seconds"],"120")
        from midas_core.initial_decisions import choose_entry
        decisions=[row["evaluation"]["decision"] for row in r["candidates"]]
        # Direct selector requires the same comparison profile; use same-size
        # distinct instruments for that path below.
        other=EquityInstrument("XYZ","US_STOCK","fixture-other")
        same=self.candidate(quantity=2,net="4",instrument=other)
        same["forecasts"][0]["estimate"]["expected_holding_seconds"]="120"
        r=self.compare(slow,same)
        decisions=[row["evaluation"]["decision"] for row in r["candidates"]]
        self.assertEqual(choose_entry(decisions)["symbol"],"XYZ")
        # Probability remains primary even if the higher probability is slower.
        slow["forecasts"][0]["estimate"]["probabilities"]["profit"]=".99"
        self.assertEqual(self.compare(slow,fast)["selected"]["quantity"],2)

    def test_missing_duration_retains_existing_tie_break(self):
        a=self.candidate(quantity=2,net="4")
        b=self.candidate(quantity=4,net="4")
        b["forecasts"][0]["estimate"]["expected_holding_seconds"]="120"
        self.assertEqual(self.compare(a,b)["selected"]["quantity"],2)
        a["forecasts"][0]["estimate"]["expected_holding_seconds"]="NaN"
        self.assertEqual(self.compare(a,b)["selected"]["quantity"],2)

    def test_lower_quantity_can_have_higher_net_not_linear_scaling(self):
        r=self.compare(self.candidate(quantity=2,net="4"),
                       self.candidate(quantity=4,net="2"))
        self.assertEqual(r["selected"]["quantity"],2)
        self.assertEqual(Decimal(r["selected"]["expected_net"]),4)

    def test_compare_distinct_instruments_on_common_net_basis(self):
        other=EquityInstrument("XYZ","US_STOCK","fixture-other")
        a=self.candidate(quantity=2,net="2")
        b=self.candidate(quantity=3,net="4",instrument=other)
        r=self.compare(a,b)
        self.assertEqual(r["selected"]["symbol"],"XYZ")
        self.assertEqual(r["selected"]["quantity"],3)
        # Different historical window must not be silently treated as the
        # same evidence basis for choosing the best candidate.
        r=self.compare(a,self.candidate(quantity=3,net="4",instrument=other,window=10))
        self.assertEqual(r["status"],"incomparable_outcome_basis")
        self.assertIsNone(r["selected"])

    def test_compare_intraday_stock_and_option_on_common_dollar_basis(self):
        stock=self.candidate(quantity=2,net="2")
        option=self.candidate(kind="spy_0dte",quantity=1,net="3",
                              values=[".04",".05",".06"])
        r=self.compare(stock,option)
        self.assertEqual(r["status"],"next_entry_selected")
        self.assertEqual(r["selected"]["trade_type"],"spy_0dte")
        self.assertEqual(r["selected"]["quantity_unit"],"contracts")
        self.assertEqual(Decimal(r["selected"]["expected_net"]),3)

    def test_equal_net_prefers_lower_capital_at_risk_and_equal_tie_not_arbitrary(self):
        a=self.candidate(quantity=2,net="4")
        b=self.candidate(quantity=4,net="4")
        self.assertEqual(self.compare(a,b)["selected"]["quantity"],2)
        other=EquityInstrument("XYZ","US_STOCK","fixture-other")
        r=self.compare(a,self.candidate(quantity=2,net="4",instrument=other))
        self.assertEqual(r["status"],"equal_net_and_exposure")
        self.assertIsNone(r["selected"])

    def test_no_funds_risk_or_same_bank_proof_no_selection(self):
        a=self.candidate(quantity=2)
        del a["context"]["context_evidence"]["risk_screen_approved"]
        self.assertEqual(self.compare(a)["status"],"no_supported_funded_entry")
        a=self.candidate(quantity=2)
        changed=dict(self.snapshot,equity="501")
        b=self.candidate(quantity=3,snapshot=changed)
        r=self.compare(a,b)
        self.assertEqual(r["status"],"account_comparison_unverified")
        self.assertIsNone(r["selected"])

    def test_hold_and_sell_reviews_are_not_ranked_away(self):
        self.snapshot["positions"]=[dict(account=self.account,contract_id=STOCK.provider_id,
                                      instrument_identity=STOCK.instrument,
                                      quantity=2,available_quantity=2)]
        other=EquityInstrument("XYZ","US_STOCK","fixture-other")
        a=self.candidate(quantity=2,held=2,delta="-1")
        b=self.candidate(quantity=2,instrument=other)
        r=self.compare(a,b)
        self.assertEqual(r["status"],"independent_position_review_first")
        self.assertIsNone(r["selected"])
        self.assertEqual(len(r["holding_and_exception_review_ids"]),1)
        hold=next(c for c in r["candidates"] if c["holding_review"])
        self.assertEqual(hold["evaluation"]["decision"]["action"],"SELL")
        a=self.candidate(quantity=2,held=2,delta="1")
        r=self.compare(a,b)
        self.assertEqual(r["selected"]["symbol"],"XYZ")
        self.assertEqual(len(r["holding_and_exception_review_ids"]),1)

    def test_no_supported_alternative_is_not_invented(self):
        a=self.candidate(quantity=1,net="-1")
        b=self.candidate(quantity=2,net="5")
        b["forecasts"]=[]
        r=self.compare(a,b)
        self.assertEqual(r["status"],"no_supported_funded_entry")
        self.assertIsNone(r["selected"])
        self.assertFalse(r["exhaustive"])
