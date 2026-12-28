from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import unittest

from midas_core.multiday_stock_discovery import discover,discover_events
from midas_core.pattern_profit_learning import Conditions
from midas_core.prospective_outcome_ledger import Observation
from midas_core.session_calendar import session_hours
from midas_core.trade_opportunity import EquityInstrument,VerifiedQuote,CostEstimate

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","fixture-listing")
C=CostEstimate("fixture",100,"1",".5",".5")


def quote(at,bid,*,size=500):
    return VerifiedQuote(E,"fixture",at.isoformat(),at,at+S,str(bid),
                str(Decimal(str(bid))+Decimal(".01")),size,size,0,"synthetic")


def context(q,**labels):
    return Conditions("fixture-context.v1",tuple(sorted(labels.items())),
                      ("feature-"+q.evidence_id,),q.evidence_id,q.available_at)


def run(qs,ctx,**changes):
    params=dict(instrument=E,scope_id="fixture-scope",provenance="synthetic",
                as_of=qs[-1].available_at,costs=C,carry_per_session="1.50",
                lengths=[1],max_gap=timedelta(minutes=3),
                feature_version="fixture-context.v1",feature_names=["news","rumor"],
                combination_order=2,min_occurrences=1,min_completed=1,top=1000)
    params.update(changes)
    return discover_events(qs,ctx,**params)


def pair(report,entry,exit):
    return next(x for x in report["ranked"] if x["entry_condition"]==entry
                and x["exit_condition"]==exit)


class StockDiscoveryTests(unittest.TestCase):
    def test_news_entry_rumor_exit_and_hold_increment(self):
        qs=[quote(T+i*60*S,b) for i,b in enumerate(
            ["2.20","2.40","2.35","2.10","2.20","2.30"])]
        ctx=[context(q,news=n,rumor=r) for q,n,r in zip(qs,
             ["positive","neutral","neutral","positive","neutral","neutral"],
             ["none","none","negative","none","none","negative"])]
        report=run(qs,ctx)
        result=pair(report,{"news":"positive"},{"rumor":"negative"})
        self.assertEqual(result["completed"],2)
        self.assertEqual(Decimal(result["complete_sample_total_net"]),29)
        self.assertEqual(result["median_elapsed_seconds"],120)
        self.assertEqual(result["median_holding_sessions"],0)
        checkpoint=next(x for x in result["hold_vs_sell"] if x["condition"]=={"news":"neutral"})
        self.assertEqual(checkpoint["completed"],2)
        self.assertEqual(Decimal(checkpoint["expected_incremental_net"]),Decimal("2.5"))
        self.assertEqual(Decimal(checkpoint["probability_holding_better"]),Decimal(".5"))
        self.assertEqual(report["candidate_pairs"],report["evaluated_pairs"])
        self.assertFalse(report["actual_fills"])
        self.assertFalse(report["order_authorized"])
        self.assertFalse(report["method_selected"])
        self.assertEqual(report,run(qs,ctx))
        pair(report,{"news":"positive","rumor":"none"},{"rumor":"negative"})

    def test_quote_sequence_warmup_and_first_matching_exit(self):
        qs=[quote(T+i*60*S,b) for i,b in enumerate(["2.10","2.20","2.40","2.35"])]
        report=run(qs,[None]*len(qs),feature_names=[],combination_order=1)
        result=pair(report,{"quote_sequence_1":"U"},{"quote_sequence_1":"D"})
        self.assertEqual(result["completed"],1)
        self.assertEqual(Decimal(result["complete_sample_total_net"]),12)
        self.assertEqual(result["unknown_entry_observations"],0)

    def test_cross_session_carry_and_no_imposed_duration(self):
        a=session_hours(date(2026,12,22))[1].astimezone(timezone.utc)
        b=session_hours(date(2026,12,23))[0].astimezone(timezone.utc)
        qs=[quote(t,p) for t,p in [(a-120*S,"2.20"),(a-60*S,"2.40"),
                                   (b+60*S,"2.30"),(b+120*S,"2.35")]]
        ctx=[context(q,news=n,rumor=r) for q,n,r in zip(qs,
             ["positive","neutral","neutral","neutral"],["none","none","none","negative"])]
        result=pair(run(qs,ctx),{"news":"positive"},{"rumor":"negative"})
        self.assertEqual(Decimal(result["complete_sample_total_net"]),Decimal("10.50"))
        self.assertEqual(result["median_holding_sessions"],1)
        checkpoint=next(x for x in result["hold_vs_sell"] if x["condition"]=={"news":"neutral"})
        self.assertEqual(checkpoint["completed"],1)
        self.assertEqual(Decimal(checkpoint["expected_incremental_net"]),Decimal("-6.50"))

    def test_missing_exit_feature_and_capture_gap_not_ranked(self):
        qs=[quote(T+i*60*S,b) for i,b in enumerate(["2.20","2.40","2.35"])]
        ctx=[context(qs[0],news="positive",rumor="none"),
             context(qs[1],news="neutral",rumor="unknown"),
             context(qs[2],news="neutral",rumor="negative")]
        report=run(qs,ctx)
        def target(x):
            return x["entry_condition"]=={"news":"positive"} and x["exit_condition"]=={"rumor":"negative"}
        self.assertFalse(any(target(x) for x in report["ranked"]))
        row=next(x for x in report["incomplete_examples"] if target(x))
        self.assertEqual(row["unresolved_reason"],"exit_condition_unknown")
        self.assertIsNone(row["complete_sample_total_net"])
        qs[-1]=quote(T+600*S,"2.35")
        ctx=[context(q,news=n,rumor=r) for q,n,r in zip(qs,
             ["positive","neutral","neutral"],["none","none","negative"])]
        report=run(qs,ctx)
        self.assertEqual(report["coverage_gaps"],1)
        row=next(x for x in report["incomplete_examples"] if target(x))
        self.assertEqual(row["unresolved_reason"],"coverage_gap_while_held")

    def test_unknown_scope_and_future_feature_rejected(self):
        qs=[quote(T,"2.20"),quote(T+60*S,"2.35")]
        ctx=[context(q,news="positive",rumor="none") for q in qs]
        with self.assertRaises(ValueError):
            run(qs,ctx,provenance="reserved")
        with self.assertRaises(ValueError):
            run(qs,ctx,as_of=T)
        ctx[0]=Conditions("fixture-context.v1",(("news","positive"),),
                         ("future",),qs[0].evidence_id,T+10*S)
        with self.assertRaises(ValueError):
            run(qs,ctx)
        self.assertEqual(run(qs,[None,None],feature_names=[],max_work=1)["status"],
                         "work_bound_exceeded")

    def test_daily_comparator_uses_consecutive_known_closes_and_quote_prices(self):
        days=[date(2026,12,d) for d in (17,18,21,22,23,24)]
        closes=[]
        qs=[]
        for i,(day,p,b) in enumerate(zip(days,["2.00","2.10","2.20","2.00","2.00","2.00"],
                ["2.00","2.10","2.20","2.40","2.35","2.30"])):
            opening,end=[x.astimezone(timezone.utc) for x in session_hours(day)]
            closes.append(Observation(E.instrument,"fixture-daily","raw","regular",i,
                                      end,end+S,p,f"close-{day}"))
            qs.append(quote(opening+300*S,b))
        params=dict(instrument=E,scope_id="fixture-scope",provenance="synthetic",
                    as_of=closes[-1].available_at,costs=C,carry_per_session="1",
                    lengths=[1],decision_offset_minutes=5,quote_window_seconds=60,
                    min_occurrences=1,min_completed=1,top=1000)
        report=discover(closes,qs,**params)
        result=next(x for x in report["ranked"] if x["pattern"]=="U/D")
        self.assertEqual(result["completed"],1)
        self.assertEqual(Decimal(result["complete_sample_total_net"]),10)
        self.assertEqual(result["median_holding_sessions"],2)
        with self.assertRaises(ValueError):
            discover(closes[:2]+closes[3:],qs,**params)
