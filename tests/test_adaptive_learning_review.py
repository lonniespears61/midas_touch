from datetime import datetime,timedelta,timezone
from dataclasses import replace
from pathlib import Path
import json
import sqlite3
from contextlib import closing
import tempfile
import unittest
from unittest.mock import patch

from midas_core.adaptive_learning_review import review
from midas_core.market_learning_bridge import (
    ADAPTIVE_CANDIDATES, MarketLearningBridge, current_session,
)
from midas_core.persistent_probability_learning import PersistentLearning
from midas_core.probability_learning import LearningKey
from midas_core.prospective_outcome_ledger import Observation,ProspectiveLedger,_iso

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
EARLY=T-timedelta(days=11)
M=timedelta(minutes=1)


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.sqlite3'
        self.now=EARLY

    def ledger(self):
        return ProspectiveLedger(self.path,provenance='synthetic',clock=lambda:self.now)

    def obs(self,at,price,available=None):
        return Observation('SPY','fixture','close','regular',current_session(at),
                           at,available or at,str(price),_iso(at))

    def key(self,window):
        return LearningKey('SPY','fixture','close','regular',
            f'lookback=0;window={window};session_gap.v1:pooled',1,window)

    def report(self,**kw):
        options=dict(first=T.date(),last=T.date(),instrument='SPY',feed='fixture',
                     price_basis='close',horizon=1,candidates=((0,5),(0,10)),clock=lambda:self.now)
        return review(self.path,**(options|kw))

    def test_windows_adapt_after_expiry_and_restart(self):
        keys=(self.key(5),self.key(10))
        self.assertGreater(current_session(T)-current_session(EARLY),4)
        self.assertLess(current_session(T)-current_session(EARLY),10)
        with self.ledger() as l:
            p=PersistentLearning(l)
            first=p.issue_many(keys,self.obs(EARLY,100))
            self.assertTrue(all(f['forecast'].probabilities is None for f in first['forecasts']))
            self.now=EARLY+M
            self.assertEqual(len(l.accept(self.obs(self.now,101))),2)
        with self.ledger() as l:
            p=PersistentLearning(l)
            self.now=T
            first=p.issue_many(keys,self.obs(T,100))
            self.assertEqual([f['forecast'].n for f in first['forecasts']],[0,1])
            self.now=T+M
            self.assertEqual(len(l.accept(self.obs(self.now,99))),2)
            second=p.issue_many(keys,self.obs(self.now,99))
            forecasts=[f['forecast'] for f in second['forecasts']]
            self.assertEqual([f.probabilities for f in forecasts],[(0,1,0),(.5,.5,0)])
            self.assertEqual(forecasts[0].decision_at,forecasts[1].decision_at)
            self.assertEqual(p.issue_many(keys,self.obs(self.now,99))['status'],'already_recorded')
            self.now=T+2*M
            self.assertEqual(len(l.accept(self.obs(self.now,100))),2)
            r=self.report()
            self.assertEqual(r['coverage']['matched'],1)
            self.assertEqual(r['coverage']['abstained'],1)
            self.assertGreater(r['coverage']['missing'],0)
            self.assertEqual(r['candidates'][0]['directional_accuracy'],0)
            self.assertAlmostEqual(r['candidates'][0]['brier'],2.)
            self.assertAlmostEqual(r['candidates'][1]['brier'],.5)
            self.assertEqual(r['candidates'][0]['calibration']['down'][4]['observed_frequency'],0)
            self.assertTrue(r['continue_learning'])
            self.assertFalse(r['model_selected'])
            self.assertFalse(r['independently_validated'])
            # A poor prediction still supplies learning evidence exactly once.
            self.assertEqual(p.learn(current_session(T))['learned'],2)
            self.assertEqual(p.estimate(keys[0])['probabilities'],{'up':.5,'down':.5,'unchanged':0})
            self.assertEqual(p.learn(current_session(T))['learned'],0)
            self.assertEqual(self.report(as_of=T+M)['coverage']['matched'],0)

    def test_batch_rollback_partial_prior_and_delayed_feedback(self):
        keys=(self.key(5),self.key(10))
        self.now=T
        with self.ledger() as l:
            p=PersistentLearning(l)
            original=l._record_forecast
            calls=[]
            def fail_second(*args,**kwargs):
                calls.append(1)
                if len(calls)==2:
                    raise RuntimeError('injected failure')
                return original(*args,**kwargs)
            with patch.object(l,'_record_forecast',side_effect=fail_second):
                with self.assertRaises(RuntimeError):
                    p.issue_many(keys,self.obs(T,100))
            self.assertEqual(l.db.execute('SELECT COUNT(*) FROM forecasts').fetchone()[0],0)
            p.issue(keys[0],self.obs(T,100))
            with self.assertRaises(ValueError):
                p.issue_many(keys,self.obs(T,100))
            self.now=T+2*M
            l.accept(self.obs(T+M,101,self.now))
            self.assertEqual(p.learn(current_session(T))['learned'],1)
            self.assertEqual(p.learn(current_session(T))['learned'],0)
            self.assertEqual(self.report()['coverage']['incomplete'],1)

    def test_bridge_opt_in_uses_same_clock_and_no_duplicate_cohorts(self):
        source=Path(self.tmp.name)/'source.sqlite3'
        with closing(sqlite3.connect(source)) as db, db:
            db.execute('CREATE TABLE captures (received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))')
        self.now=T
        with self.ledger() as l, MarketLearningBridge(source,l,verified_feed='fixture',
                price_basis='close',bar_time='start',candidates=ADAPTIVE_CANDIDATES) as b:
            bars={T-M:self.obs(T-M,99),T:self.obs(T,100)}
            self.assertEqual(b._issue(bars,self.now,current_session(T)),(10,0))
            self.assertEqual(b._issue(bars,self.now,current_session(T)),(0,0))
            records=[json.loads(row[0]) for row in l.db.execute('SELECT payload FROM forecasts')]
            self.assertEqual(len({r['decision_at'] for r in records}),1)
            self.assertEqual({r['key']['window_sessions'] for r in records},{5,10,20,60,90})
            self.now=T+15*M
            self.assertEqual(len(l.accept(self.obs(self.now,101))),10)
            r=self.report(horizon=15,candidates=None)
            self.assertEqual(r['coverage']['abstained'],1)
            self.assertEqual(r['coverage']['matched'],0)

    def test_delayed_outcome_report_is_as_of_and_rejects_mixed_cutoff(self):
        keys=(self.key(5),self.key(10))
        self.now=T
        with self.ledger() as l:
            p=PersistentLearning(l)
            p.issue(keys[0],self.obs(T,100))
            self.now+=timedelta(seconds=1)
            p.issue(keys[1],self.obs(T,100))
            self.now=T+2*M
            l.accept(self.obs(T+M,101,self.now))
            self.assertEqual(self.report()['coverage']['incompatible'],1)
            nextref=self.now
            p.issue_many(keys,self.obs(nextref,100))
            self.now=nextref+M
            self.assertEqual(self.report()['coverage']['pending'],1)
            self.now+=M
            l.accept(self.obs(nextref+M,101,self.now))
            self.assertEqual(self.report()['coverage']['matched'],1)
            self.assertEqual(self.report(as_of=nextref+M)['coverage']['pending'],1)


if __name__=='__main__':
    unittest.main()
