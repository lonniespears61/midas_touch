from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import unittest

from research.shared_probability import Market, Close, Session, ProbabilityEngine, MINUTE

T = datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc)
SPY = Market('SPY', 'equity', 'test', 'close', 'regular')
HOLDING = Market('HELD', 'equity', 'test', 'close', 'regular')
LOW = Market('LOW', 'equity', 'test', 'close', 'premarket')
OPTION = Market('SPY-20260106-C-600', 'option', 'test', 'mid', 'regular')


def session(market, start, prices, minutes=80):
    return Session(market, start, start + minutes * MINUTE,
                   tuple(Close(start + i*MINUTE, start + i*MINUTE, p)
                         for i,p in enumerate(prices,1)))


class SharedProbabilityTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = T + timedelta(days=1)
        self.engine = ProbabilityEngine([session(SPY,T,[100+i for i in range(80)]),
                                        session(HOLDING,T,[200-i for i in range(80)]),
                                        session(LOW,T,[2.0]*80),
                                        session(OPTION,T,[1+i/100 for i in range(80)])], self.cutoff)

    def current(self, m):
        return session(m,self.cutoff,[100+i for i in range(9)])

    def test_all_workstreams_and_contracts(self):
        for market, direction in [(SPY,'up'),(HOLDING,'down'),(LOW,'unchanged'),(OPTION,'up')]:
            s = self.current(market)
            forecasts = self.engine.predict(s,s.closes[-1].end)
            self.assertEqual(len(forecasts),6)
            for f in forecasts:
                self.assertEqual(f['status'],'exploratory')
                self.assertEqual(f['outcomes'][direction]['probability'],1.)
                self.assertEqual(f['market']['instrument_id'],market.instrument_id)
                self.assertEqual(sum(x['probability'] for x in f['outcomes'].values()),1.)
            json.dumps(forecasts,allow_nan=False)

    def test_unknown_profiles_never_inherit_spy(self):
        for m in (replace(SPY,instrument_id='NEW'),replace(SPY,feed='other'),
                  replace(SPY,session_kind='premarket'),replace(OPTION,instrument_id='different-contract')):
            s=self.current(m)
            self.assertEqual(self.engine.predict(s,s.closes[-1].end)[0]['status'],'no_matching_history')

    def test_gap_staleness_and_future_inputs(self):
        s=self.current(SPY)
        self.assertEqual(self.engine.predict(replace(s,closes=s.closes[:4]+s.closes[5:]),s.closes[-1].end)[0]['status'],'warmup_or_gap')
        self.assertEqual(self.engine.predict(s,s.closes[-1].end+MINUTE)[0]['status'],'missing_current_close')
        with self.assertRaises(ValueError): self.engine.predict(s,s.closes[-2].end)
        with self.assertRaises(ValueError): self.engine.predict(replace(s,closes=s.closes[:-1]+(replace(s.closes[-1],available=s.closes[-1].end+MINUTE),)),s.closes[-1].end)

    def test_training_cutoff_and_overlap(self):
        s=session(SPY,T,[100]*80)
        with self.assertRaises(ValueError): ProbabilityEngine([s],T+MINUTE)
        with self.assertRaises(ValueError): ProbabilityEngine([s,s],self.cutoff)
        with self.assertRaises(ValueError): self.engine.predict(s,T+9*MINUTE)

    def test_delayed_training_features_are_not_eligible(self):
        s=session(SPY,T,[100]*80)
        s=replace(s,closes=tuple(replace(b,available=b.end+MINUTE) for b in s.closes))
        empty=ProbabilityEngine([s],self.cutoff)
        current=self.current(SPY)
        self.assertEqual(empty.predict(current,current.closes[-1].end)[0]['status'],'no_matching_history')

    def test_horizon_boundary_and_gaps_in_training(self):
        s=self.current(SPY)
        short=replace(s,end=s.start+10*MINUTE)
        f=self.engine.predict(short,short.closes[-1].end)
        self.assertEqual(f[0]['status'],'exploratory')
        self.assertTrue(all(x['status']=='outside_session_horizon' for x in f[1:]))
        g=session(SPY,T,[100]*18)
        g=replace(g,closes=g.closes[:9]+g.closes[10:])
        empty=ProbabilityEngine([g],self.cutoff)
        self.assertEqual(empty.predict(s,s.closes[-1].end)[0]['status'],'no_matching_history')

if __name__=='__main__': unittest.main()
