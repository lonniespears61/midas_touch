from datetime import date, timedelta
from pathlib import Path
import json
import tempfile
import unittest

from midas_core.market_learning_bridge import _ordinals
from midas_core.news_probability_evaluation import MatchedNewsExperiment, _slots, _uncertainty, HORIZON
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger, _iso

DAY1=date(2026,12,21)
DAY2=date(2026,12,22)
M=timedelta(minutes=1)


class MatchedNewsTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/'ledger.sqlite3'
        self.now=_slots(DAY1)[0]-M

    def ledger(self):
        return ProspectiveLedger(self.path,provenance='synthetic',clock=lambda:self.now)

    def experiment(self,ledger,**changes):
        return MatchedNewsExperiment(ledger,**(dict(feed='fixture',basis='close',
            start=DAY1,evaluation_start=DAY2,end=DAY2,scope='fixture-sources.v1')|changes))

    def obs(self,at,price,available=None):
        return Observation('SPY','fixture','close','regular',_ordinals()[at.date()],
                           at,available or at,str(price),_iso(at))

    def init_news(self,l):
        l.db.execute("""CREATE TABLE IF NOT EXISTS news_observations(
            id INTEGER PRIMARY KEY, story TEXT, version TEXT, seen_at TEXT,
            ingested_at TEXT, payload TEXT)""")
        l.db.commit()

    def news(self,l,ident,version,ref,seen=None,ingested=None):
        item=dict(source='fixture',clock_consistent=True,relevance_status='candidate',
                  freshness='fresh',scope=['SPY'],affected_symbols=[])
        with l.db:
            l.db.execute('INSERT INTO news_observations VALUES(?,?,?,?,?,?)',
                         (ident,'story',version,_iso(seen or ref),_iso(ingested or ref),json.dumps(item)))

    def context(self,ref,ids=()):
        return dict(scope='fixture-sources.v1',coverage_id='verified-fixture-'+_iso(ref),
                    start=ref-M,through=ref,available_at=ref,event_ids=list(ids))

    def issue(self,e,ref,ids=()):
        self.now=ref
        return e.issue(self.obs(ref-M,99),self.obs(ref,100),self.context(ref,ids))

    def grade(self,l,ref,price,delay=0):
        target=ref+HORIZON*M
        self.now=target+delay*M
        return l.accept(self.obs(target,price,self.now))

    def test_shared_frozen_forecasts_train_and_score_after_restart(self):
        r1,r2=_slots(DAY1)[:2]
        with self.ledger() as l:
            e=self.experiment(l)
            self.init_news(l)
            self.news(l,1,'one',r1)
            self.news(l,2,'one',r1) # duplicate coverage, one canonical version
            self.assertEqual(self.issue(e,r1,(1,))['status'],'issued')
            self.assertEqual(len(self.grade(l,r1,110)),2)
            self.assertEqual(self.issue(e,r2)['status'],'issued')
            self.assertEqual(len(self.grade(l,r2,90)),2)
        with self.ledger() as l:
            e=self.experiment(l)
            ref=_slots(DAY2)[0]
            self.now=ref
            self.news(l,3,'two',ref)
            result=self.issue(e,ref,(3,))
            pair=[json.loads(l.db.execute('SELECT payload FROM forecasts WHERE id=?',(result[k],)).fetchone()[0])
                  for k in ('market_id','news_id')]
            self.assertEqual(pair[0]['probabilities'],[.5,.5,0])
            self.assertEqual(pair[1]['probabilities'],[1,0,0])
            self.assertEqual(pair[0]['decision_at'],pair[1]['decision_at'])
            self.assertEqual(pair[0]['reference'],pair[1]['reference'])
            self.assertEqual(e.issue(self.obs(ref-M,99),self.obs(ref,100),self.context(ref,(3,)))['status'],'already_recorded')
            self.now=ref+HORIZON*M
            self.assertEqual(e.report(as_of=self.now)['pending'],1)
            self.assertEqual(len(self.grade(l,ref,110,1)),2)
            report=e.report(as_of=self.now)
            self.assertEqual(report['matched'],1)
            self.assertAlmostEqual(report['improvement'],.5)
            self.assertEqual(report['matched_by_news_state'],{'event':1,'covered_no_event':0})
            self.assertFalse(report['exploratory_criteria_met'])
            self.assertFalse(report['independently_validated'])
            self.assertEqual(l.accept(self.obs(ref+HORIZON*M,110,self.now)),[])
            self.assertEqual(e.report(as_of=self.now)['matched'],1)

    def test_missing_coverage_is_not_no_news_and_cannot_backfill(self):
        with self.ledger() as l:
            e=self.experiment(l)
            self.init_news(l)
            ref=_slots(DAY2)[0]
            self.now=ref
            self.assertEqual(e.issue(self.obs(ref-M,99),self.obs(ref,100),None)['status'],'unknown_news_coverage')
            self.now=ref+HORIZON*M
            r=e.report(as_of=self.now)
            self.assertEqual((r['planned'],r['missing'],r['matched']),(1,1,0))
            with self.assertRaises(ValueError):
                e.issue(self.obs(ref-M,99),self.obs(ref,100),self.context(ref))

    def test_news_availability_and_scope_are_checked(self):
        with self.ledger() as l:
            e=self.experiment(l)
            self.init_news(l)
            ref=_slots(DAY1)[0]
            self.now=ref
            self.news(l,1,'available',ref)
            self.news(l,2,'late',ref,ingested=ref+M)
            with self.assertRaises(ValueError):
                self.issue(e,ref,())
            with self.assertRaises(ValueError):
                self.issue(e,ref,(1,2))
            with self.assertRaises(ValueError):
                e.issue(self.obs(ref-M,99),self.obs(ref,100),self.context(ref,(1,))|{'available_at':ref+M})
            self.assertEqual(self.issue(e,ref,(1,))['status'],'issued')

    def test_abstention_and_fixed_plan(self):
        with self.ledger() as l:
            e=self.experiment(l)
            self.init_news(l)
            ref=_slots(DAY2)[0]
            self.issue(e,ref)
            self.grade(l,ref,101)
            report=e.report(as_of=self.now)
            self.assertEqual((report['issued'],report['abstained'],report['matched']),(1,1,0))
            with self.assertRaises(ValueError):
                self.experiment(l,scope='different')
            self.assertEqual(len(l.outcomes_since()),2)

    def test_uncertainty_clusters_and_respects_gaps(self):
        self.assertIsNone(_uncertainty({1:.1,2:.1}))
        result=_uncertainty({1:.1,2:.2,3:.3,8:-.1,9:-.2})
        self.assertLessEqual(result['effective_days'],5)
        self.assertLess(result['lower'],result['upper'])
        self.assertEqual(result['lag_sessions'],5)


if __name__=='__main__':
    unittest.main()
