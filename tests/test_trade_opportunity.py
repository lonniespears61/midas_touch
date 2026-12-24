from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from midas_core.option_premium_learning import OptionContract
from midas_core.trade_opportunity import VerifiedQuote, QuotePair, CostEstimate, assess, EquityInstrument

T=datetime(2026,12,22,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)
C=OptionContract("SPY261222C00730000","SPY",T.date(),"730","call",100)
COST=CostEstimate("fixture-cost",1,"1",".5",".5")

def quote(minute,bid=".19",ask=".20",**changes):
    t=T+minute*M
    fields=dict(contract=C,feed="fixture",evidence_id=f"q{minute}",event_at=t,
                available_at=t+timedelta(seconds=1),bid=bid,ask=ask,bid_size=5,
                ask_size=5,delay_minutes=0,provenance="synthetic")
    fields.update(changes)
    return VerifiedQuote(**fields)

class OpportunityTests(unittest.TestCase):
    def evaluate(self,pairs,**changes):
        q=changes.pop("quote",quote(60))
        args=dict(as_of=T+60*M+timedelta(seconds=2),horizon_minutes=5,
                  exit_cutoff=T+120*M,costs=COST,min_support=2)
        args.update(changes)
        return assess(q,pairs,**args)

    def examples(self):
        return [QuotePair(quote(0),quote(5,".35",".36")),
                QuotePair(quote(10),quote(15,".10",".11"))]

    def test_profit_probability_and_expectancy_after_spread_and_costs(self):
        result=self.evaluate(self.examples())
        self.assertEqual(result["status"],"research_candidate")
        self.assertEqual(Decimal(result["probability_net_profit"]),Decimal(".5"))
        self.assertEqual(Decimal(result["expected_net_profit"]),Decimal(".5"))
        self.assertEqual(Decimal(result["average_positive_net"]),13)
        self.assertEqual(Decimal(result["average_negative_net"]),-12)
        self.assertEqual(Decimal(result["estimated_full_premium_loss_with_costs"]),22)
        self.assertEqual(Decimal(result["exit"]["estimated_break_even_bid"]),Decimal(".22"))
        self.assertFalse(result["order_authorized"])
        self.assertFalse(result["actual_fills"])
        self.assertFalse(result["method_selected"])
        self.assertEqual(result,self.evaluate(list(reversed(self.examples()))))

    def test_positive_direction_not_necessarily_profitable(self):
        pairs=[QuotePair(quote(0),quote(5,".21",".22")),
               QuotePair(quote(10),quote(15,".20",".23"))]
        result=self.evaluate(pairs)
        self.assertEqual(result["status"],"no_trade_nonpositive_mean")
        self.assertEqual(result["profitable_count"],0)
        self.assertLess(Decimal(result["expected_net_profit"]),0)

    def test_insufficient_support_and_no_transfer_from_different_entry(self):
        a,b=self.examples()
        c=QuotePair(quote(20,".29",".30"),quote(25,".60",".61"))
        result=self.evaluate([a,c])
        self.assertEqual(result["status"],"insufficient_evidence")
        self.assertEqual(result["sample_count"],1)
        self.assertIsNone(result["probability_net_profit"])
        self.assertIsNone(result["expected_net_profit"])

    def test_nonoverlapping_samples_and_duplicate_pairs(self):
        a,b=self.examples()
        overlapping=QuotePair(quote(3),quote(8,".40",".41"))
        result=self.evaluate([a,a,overlapping,b])
        self.assertEqual(result["sample_count"],2)
        self.assertEqual(result["excluded_overlaps"],1)
        self.assertEqual(result["expected_net_profit"],self.evaluate([a,b])["expected_net_profit"])

    def test_reject_future_and_other_feed_or_contract(self):
        with self.assertRaisesRegex(ValueError,"Future"):
            self.evaluate([QuotePair(quote(61),quote(66))])
        with self.assertRaisesRegex(ValueError,"transfer"):
            self.evaluate([QuotePair(quote(0,feed="other"),quote(5,feed="other"))])
        other=replace(C,provider_id="SPY261222P00730000",right="put")
        with self.assertRaisesRegex(ValueError,"transfer"):
            self.evaluate([QuotePair(quote(0,contract=other),quote(5,contract=other))])
        with self.assertRaisesRegex(ValueError,"transfer"):
            self.evaluate([QuotePair(quote(0,provenance="forward_observation"),
                                     quote(5,provenance="forward_observation"))])

    def test_reject_conflicting_quote_identity(self):
        a,b=self.examples()
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            self.evaluate([a,QuotePair(quote(0,evidence_id="revised"),a.exit)])
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            self.evaluate([a,QuotePair(quote(20,evidence_id=a.entry.evidence_id),quote(25))])

    def test_stale_delayed_crossed_missing_and_mismatched_contract(self):
        for changes in (dict(delay_minutes=15),dict(delay_minutes=None),
                        dict(bid=".30"),dict(ask_size=0),dict(bid_size=True),
                        dict(available_at=T+timedelta(seconds=6)),
                        dict(contract=replace(C,strike="731")),
                        dict(contract=replace(C,multiplier=None))):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                quote(0,**changes)
        with self.assertRaisesRegex(ValueError,"fresh"):
            self.evaluate(self.examples(),as_of=T+61*M)
        with self.assertRaises(ValueError):
            self.evaluate(self.examples(),horizon_minutes=1)
        with self.assertRaises(ValueError):
            CostEstimate("unknown",1,None,"0","0")

    def test_cutoff_and_quantity_are_explicit_no_trade_states(self):
        result=self.evaluate(self.examples(),exit_cutoff=T+64*M)
        self.assertEqual(result["status"],"no_trade_target_beyond_cutoff")
        result=self.evaluate(self.examples(),costs=CostEstimate("size",6,"0","0","0"))
        self.assertEqual(result["status"],"no_trade_insufficient_displayed_size")



E=EquityInstrument("ABCD","US_STOCK","fixture-listing-1")
ETF=EquityInstrument("SPY","US_ETF","fixture-etf-listing")


class EquityOpportunityTests(unittest.TestCase):
    evaluate=OpportunityTests.evaluate
    examples=OpportunityTests.examples

    def stock_quote(self,minute,bid="2.19",ask="2.20",**changes):
        fields=dict(contract=E,bid_size=500,ask_size=500)
        fields.update(changes)
        return quote(minute,bid,ask,**fields)

    def stock_examples(self,**changes):
        return [
            QuotePair(self.stock_quote(0,**changes),self.stock_quote(5,"2.35","2.36",**changes)),
            QuotePair(self.stock_quote(10,**changes),self.stock_quote(15,"2.10","2.11",**changes)),
        ]

    def test_stock_share_math_and_common_usd_output(self):
        result=self.evaluate(self.stock_examples(),quote=self.stock_quote(60),
                             costs=CostEstimate("fixture-stock",100,"1",".5",".5"))
        self.assertEqual(result["status"],"research_candidate")
        self.assertEqual(result["instrument_type"],"stock")
        self.assertEqual(result["instrument_id"],"ABCD")
        self.assertEqual(result["quantity_unit"],"shares")
        self.assertEqual(result["entry"]["side"],"buy")
        self.assertEqual(result["exit"]["side"],"sell")
        self.assertEqual(Decimal(result["purchase_exposure"]),220)
        self.assertEqual(Decimal(result["estimated_full_purchase_loss_with_costs"]),222)
        self.assertEqual(Decimal(result["expected_net_profit"]),Decimal(".5"))
        self.assertEqual(Decimal(result["probability_net_profit"]),Decimal(".5"))
        self.assertEqual(Decimal(result["exit"]["estimated_break_even_bid"]),Decimal("2.22"))
        self.assertFalse(result["order_authorized"])
        self.assertFalse(result["actual_fills"])
        self.assertNotIn("maximum_premium_at_risk",result)

    def test_etf_and_option_have_same_research_units_but_not_interchangeable(self):
        opt=self.evaluate(self.examples())
        etf=self.evaluate(self.stock_examples(contract=ETF),
                          quote=self.stock_quote(60,contract=ETF),
                          costs=CostEstimate("fixture-etf",100,"1",".5",".5"))
        self.assertEqual(etf["instrument_type"],"etf")
        self.assertEqual(opt["instrument_type"],"option")
        self.assertEqual(opt["quantity_unit"],"contracts")
        self.assertEqual(etf["expected_net_profit"],opt["expected_net_profit"])
        for pair in self.examples()+self.stock_examples():
            with self.assertRaisesRegex(ValueError,"transfer"):
                self.evaluate([pair],quote=self.stock_quote(60,contract=ETF))
        with self.assertRaises(ValueError):
            EquityInstrument("ABCD","US_STOCK","")

    def test_stock_evidence_across_days_requires_same_listing_and_no_lookahead(self):
        earlier=T-timedelta(days=1)
        def previous(minute,bid="2.19",ask="2.20"):
            event=earlier+minute*M
            return self.stock_quote(minute,bid,ask,event_at=event,
                                    available_at=event+timedelta(seconds=1),
                                    evidence_id=f"previous-{minute}")
        pairs=[QuotePair(previous(0),previous(5,"2.35","2.36"))]+self.stock_examples()[1:]
        result=self.evaluate(pairs,quote=self.stock_quote(60),
                             costs=CostEstimate("fixture-stock",100,"1",".5",".5"))
        self.assertEqual(result["sample_count"],2)
        other=replace(E,security_id="different-share-class")
        with self.assertRaisesRegex(ValueError,"transfer"):
            self.evaluate(pairs,quote=self.stock_quote(60,contract=other))

    def test_extended_hours_require_explicit_verified_policy_and_matching_session(self):
        policy={"premarket_open":"04:00","premarket_codes":["PRE"]}
        early=T-timedelta(hours=4)
        def pre(minute,bid="2.19",ask="2.20",**changes):
            t=early+minute*M
            fields=dict(event_at=t,available_at=t+timedelta(seconds=1),
                        evidence_id=f"pre-{minute}",session_kind="premarket",
                        session_policy=policy)
            fields.update(changes)
            return self.stock_quote(minute,bid,ask,**fields)
        with self.assertRaises(ValueError):
            pre(0,session_policy=None)
        pairs=[QuotePair(pre(0),pre(5,"2.35","2.36")),
               QuotePair(pre(10),pre(15,"2.10","2.11"))]
        result=self.evaluate(pairs,quote=pre(60),
                             as_of=early+60*M+timedelta(seconds=2),
                             exit_cutoff=early+120*M,
                             costs=CostEstimate("fixture-stock",100,"1",".5",".5"))
        self.assertEqual(result["status"],"research_candidate")
        self.assertEqual(result["session_kind"],"premarket")
        with self.assertRaises(ValueError):
            QuotePair(pre(0),self.stock_quote(5))
        mixed=self.evaluate(pairs+self.stock_examples(),quote=self.stock_quote(60),
                            costs=CostEstimate("fixture-stock",100,"1",".5",".5"))
        self.assertEqual(mixed["sample_count"],2)
        with self.assertRaises(ValueError):
            pre(0,contract=C)

if __name__=="__main__":
    unittest.main()
