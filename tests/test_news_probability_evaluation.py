from contextlib import closing
from datetime import date, timedelta
import sqlite3
from pathlib import Path
import json
import tempfile
import unittest

from midas_core.ben_news_learning import NewsEvidence
from midas_core.cronkite_trigger_context import CronkiteTriggerContext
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


    def recorded_setup(self,l):
        self.source_path=Path(self.folder.name)/'cronkite.sqlite3'
        with closing(sqlite3.connect(self.source_path)) as db,db:
            db.executescript("""CREATE TABLE observations(id INTEGER PRIMARY KEY,story TEXT,
                source TEXT,identity TEXT,fingerprint TEXT,observed_at TEXT,payload TEXT);
                CREATE TABLE poll_history(source TEXT,attempted REAL,finished REAL,state TEXT,
                    result TEXT,PRIMARY KEY(source,attempted));""")
        news=NewsEvidence(self.source_path,l)
        self.addCleanup(news.__exit__,None,None,None)
        adapter=CronkiteTriggerContext(news,{'sources':[{'id':'wire'},{'id':'official'}]})
        return self.experiment(l,scope=adapter.scope),news,adapter

    def poll(self,at,source,*,state='ok',finished=None):
        with closing(sqlite3.connect(self.source_path)) as db,db:
            db.execute('INSERT INTO poll_history VALUES(?,?,?,?,?)',
                       (source,at.timestamp(),(finished or at).timestamp(),state,'{}'))

    def source_story(self,at,source,*,story='one',title='A release'):
        payload=dict(title=title,excerpt='release',status='official',
                     relevance_status='candidate',freshness_status='fresh',
                     affected_symbols=[],scope=['SPY'])
        with closing(sqlite3.connect(self.source_path)) as db,db:
            db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                       (story,source,'https://example.invalid/'+story,'fixture',_iso(at),json.dumps(payload)))

    def healthy(self,ref):
        for source in ('wire','official'):
            self.poll(ref-2*M,source)

    def recorded_issue(self,e,ref,adapter):
        self.now=ref
        return e.issue(self.obs(ref-M,99),self.obs(ref,100),recorded_coverage=adapter)

    def test_recorded_healthy_no_event_and_deduplicated_event(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            r1,r2=_slots(DAY1)[:2]
            self.healthy(r1)
            self.assertEqual(self.recorded_issue(e,r1,adapter)['status'],'issued')
            self.grade(l,r1,99)
            self.healthy(r2)
            self.source_story(r2-M/2,'wire')
            self.source_story(r2-M/2,'official')
            self.now=r2
            news.ingest(self.now)
            self.assertEqual(self.recorded_issue(e,r2,adapter)['status'],'issued')
            records=[json.loads(x[0]) for x in l.db.execute(
                'SELECT evidence FROM matched_news_pairs ORDER BY reference_at')]
            self.assertEqual([r['state'] for r in records],['covered_no_event','event'])
            self.assertEqual(records[1]['event_ids'],[1])
            self.assertNotEqual(records[0]['coverage_id'],records[1]['coverage_id'])
            self.assertEqual(records[1]['available_at'],_iso(r2))
            proof=records[1]['recorded_health']
            self.assertEqual(proof['cursor'],2)
            self.assertEqual({p[0] for p in proof['receipts']},{'wire','official'})

    def test_recorded_missing_source_and_backlog_are_unknown(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            ref=_slots(DAY1)[0]
            self.poll(ref-2*M,'wire')
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')
            self.poll(ref-2*M,'official')
            self.source_story(ref-M/2,'wire')
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')
            news.ingest(self.now)
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'issued')

    def test_recorded_outage_even_with_story_cannot_certify_pair(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            ref=_slots(DAY1)[0]
            self.healthy(ref)
            self.poll(ref-M/2,'wire',state='error')
            self.poll(ref-M/4,'wire')
            self.source_story(ref-M/2,'official')
            self.now=ref
            news.ingest(self.now)
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')
            self.assertEqual(l.db.execute('SELECT count(*) FROM matched_news_pairs').fetchone()[0],0)

    def test_recorded_unfinished_poll_and_wrong_scope(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            ref=_slots(DAY1)[0]
            self.healthy(ref)
            self.poll(ref-M/2,'wire',finished=ref+M)
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')
            other=CronkiteTriggerContext(news,{'sources':[{'id':'wire'}]})
            with self.assertRaises(ValueError):
                self.recorded_issue(e,ref,other)

    def test_recorded_unreadable_poll_history_is_unknown(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            ref=_slots(DAY1)[0]
            with closing(sqlite3.connect(self.source_path)) as db,db:
                db.execute('DROP TABLE poll_history')
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')
            self.assertEqual(l.db.execute('SELECT count(*) FROM matched_news_pairs').fetchone()[0],0)

    def test_recorded_out_of_scope_relevant_event_is_unknown(self):
        with self.ledger() as l:
            e,news,adapter=self.recorded_setup(l)
            ref=_slots(DAY1)[0]
            self.healthy(ref)
            self.source_story(ref-M/2,'unconfigured')
            self.now=ref
            news.ingest(self.now)
            self.assertEqual(self.recorded_issue(e,ref,adapter)['status'],'unknown_news_coverage')


if __name__=='__main__':
    unittest.main()
