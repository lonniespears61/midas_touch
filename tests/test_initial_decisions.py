from datetime import datetime,timedelta,timezone
from decimal import Decimal
import unittest

from midas_core.trade_opportunity import EquityInstrument,OptionContract,VerifiedQuote,CostEstimate
from midas_core.prospective_outcome_ledger import Observation,_iso
from midas_core.initial_decisions import compare_fixed_pattern as decide,choose_entry

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
STOCK=EquityInstrument("ABCD","US_STOCK","fixture-listing")
OPTION=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
S=timedelta(seconds=1)


def quotes(instrument,values):
    return [VerifiedQuote(instrument,"fixture",f"{instrument.provider_id}-{i}",
                          T+60*i*S,T+(60*i+1)*S,str(v),
                          str(Decimal(str(v))+Decimal(".01")),100,100,0,"synthetic")
            for i,v in enumerate(values)]


def position(q,qty=0,**changes):
    value=dict(paper_only=True,provenance="synthetic",instrument=q.contract.instrument,
               review_id="fixture-position",coverage_verified=True,observed_at=_iso(q.available_at),
               quantity=qty,available_quantity=qty)
    value.update(changes)
    return value


def run(kind,qs,qty=0,**changes):
    q=qs[-1]
    kw=dict(as_of=q.available_at,provenance="synthetic",position=position(q,qty),
            scope_id="fixture-scope",exit_cutoff=T+timedelta(hours=5),
            max_gap=timedelta(minutes=3),costs=CostEstimate("test",1,".10",".10",".10"),
            entry_budget="10")
    kw.update(changes)
    return decide(kind,qs,**kw)


def admission(q,**changes):
    a=dict(verified=True,instrument=q.contract.instrument,provenance="synthetic",
           quote_id=q.evidence_id,session="2026-12-22",previous_session="2026-12-21",
           evidence_id="fixture-admission",available_at=_iso(q.available_at),
           public_float=1000000,previous_close="1.50")
    a.update(changes)
    return a


def closes(values):
    days=(17,18,21)[-len(values):]
    return [Observation(STOCK.instrument,"daily-fixture","verified-close","regular",i,
                        datetime(2026,12,d,21,tzinfo=timezone.utc),
                        datetime(2026,12,d,21,0,1,tzinfo=timezone.utc),str(v),f"close-{d}")
            for i,(d,v) in enumerate(zip(days,values))]


class InitialDecisionTests(unittest.TestCase):
    def test_spy_baseline_all_actions_and_lineage(self):
        q=quotes(OPTION,[".06",".04",".06"])
        buy=run("spy_0dte",q)
        self.assertEqual(buy["action"],"BUY")
        self.assertEqual(buy["quantity"],1)
        self.assertEqual(buy["entry_limit"],"0.07")
        self.assertEqual(buy["symbol"],OPTION.provider_id)
        self.assertFalse(buy["order_authorized"])
        self.assertFalse(buy["actual_fills"])
        self.assertIsNone(buy["expected_net"])
        self.assertEqual(buy,run("spy_0dte",q))
        self.assertEqual(run("spy_0dte",q,qty=1)["action"],"HOLD")
        down=quotes(OPTION,[".06",".04"])
        sell=run("spy_0dte",down,qty=1)
        self.assertEqual(sell["action"],"SELL")
        self.assertEqual(sell["quantity"],1)
        self.assertEqual(run("spy_0dte",down)["action"],"NO TRADE")

    def test_budget_freshness_quantity_and_cutoff(self):
        q=quotes(OPTION,[".06",".04",".06"])
        self.assertEqual(run("spy_0dte",q,entry_budget="5")["action"],"NO TRADE")
        self.assertEqual(run("spy_0dte",q,as_of=q[-1].available_at+timedelta(seconds=10))["action"],"NO TRADE")
        self.assertEqual(run("spy_0dte",q,exit_cutoff=q[-1].available_at)["action"],"NO TRADE")
        forced=run("spy_0dte",q,qty=1,exit_cutoff=q[-1].available_at)
        self.assertEqual(forced["action"],"SELL")
        self.assertEqual(forced["reason"],"mandatory_exit_cutoff")
        self.assertTrue(run("spy_0dte",q,qty=1,exit_cutoff=q[-1].available_at,
                            position=position(q[-1],1,available_quantity=0))["review_required"])
        self.assertTrue(run("spy_0dte",q,position=None)["review_required"])
        self.assertEqual(run("spy_0dte",q,max_gap=timedelta(seconds=30))["action"],"NO TRADE")

    def test_fmp_eligibility_not_a_buy_signal(self):
        q=quotes(STOCK,["2.20","2.10","2.20"])
        self.assertEqual(run("fmp",q,admission=admission(q[-1]))["action"],"BUY")
        for changes in ({"public_float":1000001},{"previous_close":"2"},
                        {"quote_id":"wrong"},{"verified":False}):
            self.assertEqual(run("fmp",q,admission=admission(q[-1],**changes))["action"],"NO TRADE")
        up=quotes(STOCK,["2.10","2.20","2.30"])
        self.assertEqual(run("fmp",up,admission=admission(up[-1]))["action"],"NO TRADE")
        down=quotes(STOCK,["2.20","2.10"])
        self.assertEqual(run("fmp",down,qty=7)["action"],"SELL")

    def test_daily_close_signal_next_session_and_existing_holdings(self):
        q=quotes(STOCK,["2.20"])
        kw=dict(daily_scope_id="daily-scope",overnight_authorization_id="fixture-authorized")
        b=run("buy_hold",q,daily_closes=closes(["2.30","2.10","2.20"]),**kw)
        self.assertEqual(b["action"],"BUY")
        self.assertEqual(b["entry_limit"],"2.21")
        self.assertEqual(run("buy_hold",q,qty=7,daily_closes=closes(["2.10","2.20"]),**kw)["action"],"HOLD")
        self.assertEqual(run("buy_hold",q,qty=7,daily_closes=closes(["2.20","2.10"]),
                             daily_scope_id="daily-scope")["action"],"SELL")
        self.assertEqual(run("buy_hold",q,daily_closes=closes(["2.30","2.10","2.20"]),
                             daily_scope_id="daily-scope")["action"],"NO TRADE")
        self.assertTrue(run("buy_hold",q,qty=7,daily_closes=closes(["2.10","2.20"]),
                            daily_scope_id="daily-scope")["review_required"])
        self.assertTrue(run("buy_hold",q,qty=7,daily_closes=closes(["2.10"]),**kw)["review_required"])

    def test_daily_closes_missing_session_or_future_rejected(self):
        q=quotes(STOCK,["2.20"])
        seq=closes(["2.30","2.10","2.20"])
        wrong=Observation(STOCK.instrument,"daily-fixture","verified-close","regular",3,
                          datetime(2026,12,22,21,tzinfo=timezone.utc),
                          datetime(2026,12,22,21,0,1,tzinfo=timezone.utc),"2.40","future")
        for rows in (seq[:-1]+[wrong],seq[:1]+seq[:1]+seq[-1:]):
            self.assertEqual(run("buy_hold",q,daily_closes=rows,
                                 daily_scope_id="daily-scope",
                                 overnight_authorization_id="fixture-authorized")["action"],"NO TRADE")

    def test_frozen_estimate_and_ambiguous_ranking(self):
        q=quotes(OPTION,[".06",".04",".06"])
        a=run("spy_0dte",q)
        self.assertEqual(choose_entry([a]),a)
        self.assertEqual(choose_entry([a,a])["action"],"NO TRADE")
        profile=dict(instrument=OPTION.instrument,feed=q[-1].feed,session_kind="regular",
                     pattern="DU/D",stage="entry",comparison="market_all",costs=a["costs"],
                     gap_seconds=180,cutoff_offset_seconds=(q[-1].session_end-(T+timedelta(hours=5))).total_seconds(),
                     minimum=2)
        forecast=dict(forecast_id="fixture-forecast",order_authorized=False,actual_fills=False,
                      reference=q[-1].record(),recorded_at=_iso(q[-1].available_at),
                      profile=profile,estimate=dict(status="exploratory",resolved=2,unresolved=0,
                      expected_net="1.50",probabilities={"profit":".5"}))
        b=run("spy_0dte",q,forecast=forecast)
        self.assertEqual(b["expected_net"],"1.50")
        self.assertEqual(b["estimate_status"],"exploratory_not_calibrated")
        self.assertIsNone(run("spy_0dte",q,forecast={**forecast,"reference":{}})["expected_net"])
