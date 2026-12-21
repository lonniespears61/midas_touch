from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from midas_core.probability_learning import LearningKey, RollingTally
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger
from midas_core.persistent_probability_learning import PersistentLearning

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)
K=LearningKey('SPY','test','close','regular','pooled.v1',1,2)


class PersistentTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/'ledger.sqlite3'
        self.now=T

    def ledger(self):
        return ProspectiveLedger(self.path,provenance='synthetic',clock=lambda:self.now)

    def obs(self,minute,price,*,session=10,arrival=None,**changes):
        at=T+minute*M
        row=Observation('SPY','test','close','regular',session,at,
                        at if arrival is None else T+arrival*M,str(price),f'obs-{session}-{minute}')
        return replace(row,**changes)

    def test_end_to_end_delayed_feedback_and_restart(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            first=p.issue(K,self.obs(0,100))
            self.assertIsNone(first['forecast'].probabilities)
            self.now=T+2*M
            second=p.issue(K,self.obs(2,100))
            self.assertIsNone(second['forecast'].probabilities)
            self.now=T+3*M
            l.accept(self.obs(1,101,arrival=3))
        with self.ledger() as l:
            p=PersistentLearning(l)
            self.assertEqual(p.learn(10)['learned'],1)
            self.assertEqual(p.estimate(K)['probabilities']['up'],1)
            self.assertEqual(p.learn(10)['learned'],0)
            l.accept(self.obs(3,99))
            self.now=T+4*M
            f=p.issue(K,self.obs(4,100))
            self.assertEqual(f['forecast'].probabilities,(.5,.5,0))
            self.assertEqual(f['forecast'].n,2)
            self.assertEqual(p.issue(K,self.obs(4,100))['forecast_id'],f['forecast_id'])
            self.assertEqual(l.outcomes_since()[1]['forecast']['probabilities'],None)
        with self.ledger() as l:
            p=PersistentLearning(l)
            self.assertEqual(p.estimate(K)['n'],2)
            self.assertEqual(p.learn(10)['learned'],0)

    def test_expired_late_outcome_still_graded_not_learned(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            p.issue(K,self.obs(0,100))
            self.now=T+3*M
            p.learn(12)
            l.accept(self.obs(1,101,arrival=3))
            result=p.learn(12)
            self.assertEqual(result['expired'],1)
            self.assertEqual(p.estimate(K)['n'],0)
            self.assertEqual(l.coverage(10,as_of=self.now)['abstained'],1)

    def test_retained_late_session_and_expiry(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            p.issue(K,self.obs(0,100))
            self.now=T+3*M
            p.learn(11)
            l.accept(self.obs(1,101,arrival=3))
            self.assertEqual(p.learn(11)['learned'],1)
            self.assertEqual(p.estimate(K)['n'],1)
            p.learn(12)
            self.assertEqual(p.estimate(K)['n'],0)
            with self.assertRaises(ValueError):
                p.learn(11)

    def test_atomic_cursor_and_buckets_on_failure(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            other=replace(K,method='other.v1')
            p.issue(K,self.obs(0,100))
            p.issue(other,self.obs(0,100))
            self.now=T+M
            l.accept(self.obs(1,101))
            original=p._add
            calls=[]
            def fail_second(*args):
                calls.append(1)
                if len(calls)==2:
                    raise RuntimeError('injected write failure')
                return original(*args)
            with patch.object(p,'_add',side_effect=fail_second):
                with self.assertRaises(RuntimeError):
                    p.learn(10)
            self.assertEqual(p.estimate(K)['n'],0)
            self.assertEqual(p.estimate(other)['n'],0)
        with self.ledger() as l:
            p=PersistentLearning(l)
            self.assertEqual(p.learn(10)['learned'],2)
            self.assertEqual(p.estimate(K)['n'],1)
            self.assertEqual(p.estimate(other)['n'],1)
            self.assertEqual(p.learn(10)['learned'],0)

    def test_bounded_batch_defers_issuance_and_isolates_profiles(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            other=replace(K,method='other.v1')
            p.issue(K,self.obs(0,100))
            p.issue(other,self.obs(0,100))
            self.now=T+M
            l.accept(self.obs(1,101))
            self.now=T+2*M
            self.assertEqual(p.issue(K,self.obs(2,100),limit=1)['status'],'catching_up')
            issued=p.issue(K,self.obs(2,100),limit=1)
            self.assertEqual(issued['forecast'].n,1)
            self.assertEqual(p.estimate(other)['n'],1)
            self.assertEqual(p.estimate(replace(K,instrument='QQQ'))['n'],0)
            with self.assertRaises(ValueError):
                p.issue(replace(K,instrument='QQQ'),self.obs(2,100))

    def test_matches_existing_kernel_and_no_hindsight(self):
        with self.ledger() as l:
            p=PersistentLearning(l)
            m=RollingTally(K)
            m.advance(10)
            for i,price in enumerate([100,101,100,100,104]):
                self.now=T+i*M
                if i:
                    l.accept(self.obs(i,price))
                    m.learn(original,key=K,session=10,target_at=self.now,
                            available_at=self.now,as_of=self.now,
                            return_bp=l.outcomes_since()[-1]['observed_return_bp'])
                f=p.issue(K,self.obs(i,price))['forecast']
                original=m.forecast(session=10,reference_at=self.now,decision_at=self.now)
                self.assertEqual(f,original)
            self.assertEqual(p.estimate(K),m.estimate())
            self.now+=2*M
            with self.assertRaises(ValueError):
                p.issue(replace(K,method='new.v1'),self.obs(4,104))
            self.assertEqual(p.issue(K,self.obs(4,104))['status'],'already_recorded')


if __name__=='__main__':
    unittest.main()
