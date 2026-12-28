from datetime import datetime,timedelta,timezone
from decimal import Decimal
import unittest
from unittest.mock import patch

from midas_core.trade_opportunity import EquityInstrument,OptionContract,VerifiedQuote,CostEstimate
from midas_core.quote_profit_discovery import discover,discover_captured

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
S=timedelta(seconds=1)
E=EquityInstrument("ABCD","US_STOCK","listing-fixture")
C=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)


def quotes(values,instrument=E,*,times=None,size=100):
    times=times or list(range(0,len(values)*60,60))
    return [VerifiedQuote(instrument,"fixture",f"{instrument.provider_id}-{i}",
                          T+s*S,T+(s+1)*S,str(v),
                          str(Decimal(str(v))+Decimal(".01")),size,size,0,"synthetic")
            for i,(s,v) in enumerate(zip(times,values))]


def run(rows,**changes):
    args=dict(costs=CostEstimate("fixture",1,".10",".10",".10"),
              max_gap=timedelta(minutes=3),start=T,end=T+timedelta(minutes=30),
              exit_cutoff=T+timedelta(minutes=40),lengths=[1,2,3],
              min_occurrences=1,min_completed=1,top=1000)
    args.update(changes)
    return discover(rows,**args)


class QuoteProfitDiscoveryTests(unittest.TestCase):
    def test_observed_pairs_and_exact_profit(self):
        rows=quotes(["2.20","2.10","2.20","2.40","2.35"])
        r=run(rows,costs=CostEstimate("fixture",100,"1",".5",".5"))
        self.assertEqual(r["candidate_pairs"],r["supported_sequences"]**2)
        self.assertEqual(r["candidate_pairs"],r["evaluated_pairs"])
        x=next(x for x in r["ranked"] if x["pattern"]=="DU/D")
        self.assertEqual(Decimal(x["complete_sample_total_net"]),12)
        self.assertEqual(Decimal(x["max_modeled_purchase_plus_costs"]),223)
        self.assertEqual(x["completed"],1)
        self.assertEqual(x["complete_sample_profitable_fraction"],"1")
        self.assertEqual(x["holding_seconds"]["median"],120)
        self.assertFalse(r["actual_fills"])
        self.assertFalse(r["order_authorized"])
        self.assertFalse(r["method_selected"])
        self.assertEqual(r,run(rows,costs=CostEstimate("fixture",100,"1",".5",".5")))

    def test_option_multiplier_and_costs(self):
        rows=quotes(["2.20","2.10","2.20","2.40","2.35"],C)
        r=run(rows,costs=CostEstimate("fixture",1,"1",".5",".5"))
        x=next(x for x in r["ranked"] if x["pattern"]=="DU/D")
        self.assertEqual(Decimal(x["complete_sample_total_net"]),12)
        self.assertEqual(r["instrument_type"],"option")

    def test_unresolved_episode_excluded_and_gap_break(self):
        rows=quotes(["2.20","2.10","2.20","2.40","2.35","2.10","2.20"])
        r=run(rows)
        self.assertFalse(any(x["pattern"]=="DU/D" for x in r["ranked"]))
        x=next(x for x in r["incomplete_examples"] if x["pattern"]=="DU/D")
        self.assertIsNone(x["complete_sample_total_net"])
        self.assertEqual(x["unresolved_count"],1)
        self.assertEqual(x["completed"],1)
        rows=quotes(["2.20","2.10","2.20","2.40","2.35"],times=[0,60,120,180,600])
        r=run(rows)
        self.assertEqual(r["sequence_breaks"],1)
        self.assertFalse(any(x["pattern"]=="DU/D" for x in r["ranked"]))

    def test_drawdown_and_ranking(self):
        rows=quotes(["2.20","2.10","2.20","2.40","2.35","2.10","2.20","2.15"])
        r=run(rows,costs=CostEstimate("fixture",100,"1",".5",".5"))
        x=next(x for x in r["ranked"] if x["pattern"]=="DU/D")
        self.assertEqual(x["completed"],2)
        self.assertEqual(Decimal(x["complete_sample_total_net"]),4)
        self.assertEqual(Decimal(x["closed_trade_drawdown"]),8)
        nets=[Decimal(x["complete_sample_total_net"]) for x in r["ranked"]]
        self.assertEqual(nets,sorted(nets,reverse=True))

    def test_work_support_and_identity_boundaries(self):
        rows=quotes(["2.20","2.10","2.20","2.40","2.35"])
        self.assertEqual(run(rows,max_work=1)["status"],"work_bound_exceeded")
        self.assertEqual(run(rows,min_occurrences=100)["status"],"insufficient_sequence_support")
        self.assertEqual(run(rows,min_completed=100)["status"],"no_complete_supported_rule")
        with self.assertRaises(ValueError):
            run(rows+[rows[-1]])
        with self.assertRaises(ValueError):
            run(rows+quotes(["2.10"],C))
        with self.assertRaises(ValueError):
            run(rows,lengths=[5])

    def test_capture_gaps_prevent_full_window_ranking(self):
        with patch("midas_core.quote_profit_discovery.read_snapshot_window",
                   return_value=({"status":"snapshot_window_read",
                                  "excluded":{"conflicting_quote_event":1}}, {},None)):
            r=discover_captured("fixture",None,start=T,end=T+timedelta(minutes=5),
                                exit_cutoff=T+timedelta(minutes=5),costs=CostEstimate("fixture",1,0,0,0),
                                max_gap=timedelta(minutes=3),lengths=[1],min_occurrences=1,
                                min_completed=1,clock=lambda:T+timedelta(minutes=10))
        self.assertEqual(r["status"],"capture_evidence_gaps_require_review")
        self.assertIsNone(r["discovery"])
