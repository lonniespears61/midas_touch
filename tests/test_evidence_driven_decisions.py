from datetime import timedelta
from decimal import Decimal
import unittest

from midas_core.initial_decisions import decide,choose_entry
from midas_core.trade_opportunity import CostEstimate
from midas_core.prospective_outcome_ledger import _iso
from test_initial_decisions import T,OPTION,STOCK,quotes,position,admission


def scenario(kind,*,held=0,quantity=1,net="2.00",delta="1.00",news=False,
             overnight=False,values=None):
    instrument=OPTION if kind=="spy_0dte" else STOCK
    qs=quotes(instrument,values or ([".06",".08",".10"] if instrument==OPTION
                                    else ["2.10","2.20","2.30"]))
    q=qs[-1]
    costs=CostEstimate("fixture",held or quantity,".10",".10",".10")
    cutoff=T+timedelta(hours=5)
    profile=dict(instrument=q.contract.instrument,feed=q.feed,session_kind=q.session_kind,
                 pattern="UU/DD",stage="hold" if held else "entry",
                 comparison="market_plus_news" if news else "market_all",
                 costs=costs.record(),gap_seconds=180,
                 cutoff_offset_seconds=(q.session_end-cutoff).total_seconds(),
                 minimum=3)
    context={}
    if news:
        profile.update(news_scope="fixture-news",news_state="event")
        context["news"]=dict(coverage_id="fixture-coverage",scope="fixture-news",
                             state="event",through=_iso(q.event_at),
                             available_at=_iso(q.available_at),event_ids=[1])
    if overnight:
        profile["holding_scope"]="multi_session"
    estimate=dict(status="exploratory",resolved=5,unresolved=0,
                  expected_net=net,probabilities={"profit":".6"},
                  hold_comparison=dict(expected_incremental_net=delta,probability_improves=".7"))
    forecast=dict(forecast_id="fixture-frozen",reference=q.record(),
                  recorded_at=_iso(q.available_at),profile=profile,context=context,
                  estimate=estimate,actual_fills=False,order_authorized=False)
    rule=dict(rule_id="fixture-rule",evidence_id="fixture-historical-result",
              trade_type=kind,instrument=q.contract.instrument,provenance="synthetic",
              frozen_at=_iso(T-timedelta(days=1)),profile=dict(profile))
    pos=position(q,held)
    if held:
        pos.update(hold_profile=dict(profile),hold_profile_evidence_id="verified-hold-state")
    return qs,dict(as_of=q.available_at,provenance="synthetic",position=pos,
                   scope_id="verified-fixture",exit_cutoff=None if overnight else cutoff,
                   max_gap=timedelta(minutes=3),costs=costs,entry_budget="100",
                   admission=admission(q),forecast=forecast,rule=rule,
                   overnight_authorization_id="fixture-overnight" if overnight else None)


class EvidenceDrivenDecisionsTests(unittest.TestCase):
    def test_no_fixed_pattern_default_and_positive_selected_forecast(self):
        for kind in ("spy_0dte","fmp","buy_hold"):
            qs,kw=scenario(kind)
            with self.subTest(kind=kind):
                self.assertEqual(decide(kind,qs,**{**kw,"rule":None})["action"],"NO TRADE")
                d=decide(kind,qs,**kw)
                self.assertEqual(d["action"],"BUY")
                self.assertEqual(d["pattern"],"UU/DD")
                self.assertEqual(d["quantity"],1)
                self.assertFalse(d["order_authorized"])
                self.assertFalse(d["actual_fills"])
                self.assertEqual(d,decide(kind,qs,**kw))
                self.assertEqual(choose_entry([d]),d)
                self.assertEqual(decide(kind,qs,**{**kw,"entry_budget":"0"})["action"],"NO TRADE")

    def test_exact_supported_quantity_not_unproven_scaling(self):
        qs,kw=scenario("fmp",quantity=4)
        self.assertEqual(decide("fmp",qs,**kw)["quantity"],4)
        self.assertEqual(decide("fmp",qs,**{**kw,"entry_budget":"5"})["action"],"NO TRADE")
        kw["costs"]=CostEstimate("fixture",2,".10",".10",".10")
        self.assertEqual(decide("fmp",qs,**kw)["action"],"NO TRADE")

    def test_news_changes_hold_decision_without_waiting_for_daily_close(self):
        qs,kw=scenario("buy_hold",held=5,delta="1.90")
        d=decide("buy_hold",qs,**kw)
        self.assertEqual(d["action"],"HOLD")
        self.assertEqual(d["expected_incremental_net"],"1.90")
        qs,kw=scenario("buy_hold",held=5,delta="-.90",news=True)
        d=decide("buy_hold",qs,**kw)
        self.assertEqual(d["action"],"SELL")
        self.assertEqual(Decimal(d["expected_incremental_net"]),Decimal("-.90"))
        self.assertEqual(d["quantity"],5)
        self.assertFalse(d["order_authorized"])

    def test_hold_scope_and_cutoff(self):
        qs,kw=scenario("spy_0dte",held=1)
        del kw["position"]["hold_profile"]
        self.assertTrue(decide("spy_0dte",qs,**kw)["review_required"])
        kw["exit_cutoff"]=kw["as_of"]
        kw["forecast"]=kw["rule"]=None
        self.assertEqual(decide("spy_0dte",qs,**kw)["action"],"SELL")
        kw["position"]["available_quantity"]=0
        self.assertTrue(decide("spy_0dte",qs,**kw)["review_required"])

    def test_no_overnight_transfer_and_no_negative_expected_entry(self):
        qs,kw=scenario("buy_hold",overnight=True)
        self.assertEqual(decide("buy_hold",qs,**kw)["action"],"BUY")
        self.assertEqual(decide("buy_hold",qs,**{**kw,"overnight_authorization_id":None})["action"],"NO TRADE")
        kw["rule"]["profile"].pop("holding_scope")
        kw["forecast"]["profile"].pop("holding_scope")
        self.assertEqual(decide("buy_hold",qs,**kw)["action"],"NO TRADE")
        qs,kw=scenario("fmp",net="-.10")
        self.assertEqual(decide("fmp",qs,**kw)["action"],"NO TRADE")

    def test_future_or_mismatched_evidence_and_fmp_admission(self):
        qs,kw=scenario("fmp",news=True)
        self.assertEqual(decide("fmp",qs,**kw)["action"],"BUY")
        self.assertEqual(decide("fmp",qs,**{**kw,"admission":None})["action"],"NO TRADE")
        kw["rule"]["frozen_at"]=_iso(kw["as_of"])
        self.assertEqual(decide("fmp",qs,**kw)["action"],"NO TRADE")
        qs,kw=scenario("fmp",news=True)
        kw["forecast"]["context"]["news"]["state"]="covered_no_event"
        self.assertEqual(decide("fmp",qs,**kw)["action"],"NO TRADE")
        qs,kw=scenario("fmp")
        kw["forecast"]["estimate"]["unresolved"]=1
        self.assertEqual(decide("fmp",qs,**kw)["action"],"NO TRADE")
