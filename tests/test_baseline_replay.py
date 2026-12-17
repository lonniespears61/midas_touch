import unittest
from datetime import datetime
from decimal import Decimal
from midas_core.zero_dte_replay import NY, Quote, QuoteBook
from midas_core.option_candidates import structure, Exposure
from midas_core.baseline_replay import baseline_trade

class BaselineReplayTests(unittest.TestCase):
    def test_admission_and_replay(self):
        def t(h,m): return datetime(2026,1,5,h,m,tzinfo=NY)
        legs=structure("bull_put",t(9,30).date(),500,1)
        quotes=[]
        for at in (t(10,30),t(15,0)):
            for leg in legs:
                bid,ask=("0.10","0.15") if leg.quantity>0 else ("0.40","0.45")
                quotes.append(Quote(leg.contract,at,Decimal(bid),Decimal(ask),1,1))
        args=("bull_put",QuoteBook(quotes),500,t(10,30),[499,500,501],t(9,30),t(16,0))
        kw=dict(authorized=1000,buying_power=1000,existing=[],pending=[],fees=2,execution_cost=0)
        self.assertIsNotNone(baseline_trade(*args,**kw))
        with self.assertRaisesRegex(ValueError,"aggregate_risk"):
            baseline_trade(*args,**dict(kw,pending=[Exposure(250,250)]))
        with self.assertRaisesRegex(ValueError,"per_trade"):
            baseline_trade(*args,**dict(kw,authorized=100))
        with self.assertRaisesRegex(ValueError,"stale/future"):
            baseline_trade(*args[:3],t(10,31),*args[4:],**kw)
