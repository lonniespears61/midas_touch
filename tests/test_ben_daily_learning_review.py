from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import unittest

from midas_core.ben_daily_learning_review import review
from midas_core.market_learning_bridge import current_session
from midas_core.probability_learning import Forecast,LearningKey
from midas_core.prospective_outcome_ledger import Observation,ProspectiveLedger

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)
K=LearningKey('SPY','fixture','close','regular','lookback=0;window=5;session_gap.v1:pooled',1,5)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'evidence.sqlite3'
        self.now=T
        self.session=current_session(T)

    def ledger(self):
        return ProspectiveLedger(self.path,provenance='synthetic',clock=lambda:self.now)

    def obs(self,at,price,available=None):
        return Observation('SPY','fixture','close','regular',self.session,at,available or at,str(price),at.isoformat())

    def issue(self,l,key,at,p):
        f=Forecast(key,self.session,at,at,at+M,1 if p else 0,p,10 if p else None)
        return l.record_forecast(f,self.obs(at,100))

    def report(self,cutoff=None):
        return review(self.path,T.date(),as_of=cutoff,clock=lambda:self.now)

    def test_empty_is_not_learning_or_idle_trade_evidence(self):
        with self.ledger():
            pass
        r=self.report()
        self.assertEqual(r['coverage']['issued'],0)
        self.assertIn('No prospective forecasts',r['report'])
        self.assertIn('TEST ONLY',r['report'])
        self.assertFalse(r['profit_evaluated'])

    def test_matched_scores_and_delayed_outcomes_no_hindsight(self):
        pattern=replace(K,method='lookback=1;window=5;session_gap.v1:U')
        with self.ledger() as l:
            self.issue(l,K,T,(.2,.8,0))
            self.issue(l,pattern,T,(.8,.2,0))
            self.now=T+2*M
            l.accept(self.obs(T+M,101,self.now))
            self.issue(l,K,self.now,(.4,.4,.2))
            self.issue(l,pattern,self.now,None)
            self.now=T+3*M
            l.accept(self.obs(self.now,99))
            self.issue(l,K,self.now,(.4,.4,.2))
        r=self.report()
        self.assertEqual(r['coverage'],dict(issued=5,scored=3,abstained=1,awaiting_target=1,awaiting_data=0,delayed=2))
        self.assertEqual(len(r['comparisons']),1)
        c=r['comparisons'][0]
        self.assertEqual(c['matched'],1)
        self.assertAlmostEqual(c['baseline_brier'],1.28)
        self.assertAlmostEqual(c['candidate_brier'],.08)
        self.assertEqual(len(c['evidence_ids']),1)
        self.assertFalse(r['rule_changes_applied'])
        early=self.report(T+M)
        self.assertEqual(early['coverage']['awaiting_data'],2)
        self.assertEqual(early['coverage']['scored'],0)
        self.assertEqual(early['comparisons'],[])

    def test_previous_session_grades_are_separate(self):
        prev=T-timedelta(days=3)
        self.now=prev
        self.session=current_session(prev)
        with self.ledger() as l:
            self.issue(l,K,prev,(.6,.4,0))
            self.now=T
            l.accept(self.obs(prev+M,101,self.now))
        r=self.report()
        self.assertEqual(r['prior_session_grades_received_today'],1)
        self.assertEqual(r['coverage']['scored'],0)

    def test_missing_file_not_created_and_future_rejected(self):
        with self.assertRaises(FileNotFoundError):
            self.report()
        self.assertFalse(self.path.exists())
        with self.ledger():
            pass
        with self.assertRaises(ValueError):
            self.report(T+M)


if __name__=='__main__':
    unittest.main()
