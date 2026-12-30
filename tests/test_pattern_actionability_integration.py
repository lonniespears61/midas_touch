from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from midas_core.pattern_actionability import evaluate, summarize
from midas_core.trade_opportunity import EquityInstrument, OptionContract, VerifiedQuote, CostEstimate

T = datetime(2026, 12, 22, 15, tzinfo=timezone.utc)
S = timedelta(seconds=1)
E = EquityInstrument('ABCD','US_STOCK','listing-1')
C = OptionContract('SPY261222C00730000','SPY',T.date(),'730','call',100)


def quote(seconds, bid, instrument=E, size=500):
    t = T+seconds*S
    return VerifiedQuote(instrument,'synthetic-feed',str(seconds),t,t+S,str(bid),
                         str(Decimal(bid)+Decimal('.01')),size,size,0,'synthetic')


def sample(instrument=E):
    return [quote(s,b,instrument) for s,b in [(0,'2.10'),(20,'2.20'),(70,'2.40'),(80,'3.00')]]


def run(rows, **changes):
    args = dict(pattern_id='p:v1',occurrence_id='o1',frozen_at=T-timedelta(days=1),
                observation_start=T-120*S,completed_at=T,recognized=T+S,cutoff=T+300*S,
                entry_delay=10*S,exit_delay=5*S,max_wait=20*S,max_gap=70*S,
                horizon=60*S,quantity=100,costs=CostEstimate('synthetic',100,'1','.5','.5'))
    args.update(changes)
    return evaluate(rows,**args)


class QuoteIntegrationTests(unittest.TestCase):
    def test_stock_net_and_first_exit(self):
        r = run(sample())
        self.assertEqual(r['status'],'sampled_net_estimate')
        self.assertEqual((r['entry_id'],r['exit_id']),('20','70'))
        self.assertEqual(Decimal(r['sampled_gross']),19)
        self.assertEqual(Decimal(r['estimated_net']),17)
        self.assertEqual(r['observation_seconds'],120)
        self.assertEqual(r['recognition_lag_seconds'],1)
        self.assertEqual(r['holding_seconds'],50)
        self.assertFalse(r['order_authorized'])
        self.assertFalse(r['actual_fills'])
        self.assertEqual(Decimal(summarize([r])['complete_sample_mean_net']),17)

    def test_option_multiplier(self):
        r = run(sample(C),quantity=1,costs=CostEstimate('synthetic',1,'1','.5','.5'))
        self.assertEqual(Decimal(r['sampled_gross']),19)
        self.assertEqual(Decimal(r['estimated_net']),17)

    def test_unknown_cost(self):
        r = run(sample(),costs=None)
        self.assertEqual(r['status'],'sampled_pair_costs_unknown')
        self.assertEqual(Decimal(r['break_even_additional_cost']),19)
        self.assertIsNone(r['estimated_net'])
        self.assertIsNone(summarize([r])['complete_sample_mean_net'])

    def test_first_illiquid_exit_not_skipped(self):
        rows = sample()
        rows[2] = quote(70,'2.40',size=1)
        r = run(rows)
        self.assertEqual(r['exit_id'],'70')
        self.assertEqual(r['status'],'insufficient_exit_size')
        self.assertIsNone(r['estimated_net'])

    def test_no_mixed_identity_or_same_day_freeze(self):
        rows = sample()
        rows[-1] = quote(80,'3.00',C)
        with self.assertRaises(ValueError):
            run(rows)
        with self.assertRaises(ValueError):
            run(sample(),frozen_at=T-3600*S)


if __name__ == '__main__':
    unittest.main()
