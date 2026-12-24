from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import sqlite3
from contextlib import closing
import tempfile
import unittest

from midas_core.ben_news_learning import NewsEvidence,daily_news_summary
from midas_core.market_learning_bridge import MarketLearningBridge
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)


class NewsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.news=Path(self.tmp.name)/'news.sqlite3'
        self.market=Path(self.tmp.name)/'market.sqlite3'
        self.dest=Path(self.tmp.name)/'learn.sqlite3'
        self.now=T
        with closing(sqlite3.connect(self.news)) as db, db:
            db.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY,story TEXT,source TEXT,identity TEXT,fingerprint TEXT,observed_at TEXT,payload TEXT)')
        with closing(sqlite3.connect(self.market)) as db, db:
            db.execute('CREATE TABLE captures(received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))')

    def story(self,*,seen=None,title='Example release',status='reported',source='fixture',story='A',**changes):
        seen=seen or self.now
        item=dict(title=title,excerpt='Example claim',status=status,relevance_status='candidate',
                  freshness_status='fresh',affected_symbols=['SPY'],scope=['SPY'],
                  published_at=_iso(seen-M))
        item.update(changes)
        with closing(sqlite3.connect(self.news)) as db, db:
            db.execute('INSERT INTO observations(story,source,identity,fingerprint,observed_at,payload) VALUES(?,?,?,?,?,?)',
                (story,source,'https://example.invalid/article','fixture-hash',_iso(seen),json.dumps(item)))

    def capture(self,rows):
        bars=[dict(time=(at-M).isoformat(),open=p,high=p,low=p,close=p,volume=1,trading_sessions='RTH') for at,p in rows]
        with closing(sqlite3.connect(self.market)) as db, db:
            db.execute('INSERT INTO captures VALUES(?,?,?,?,?,?)',(_iso(self.now),'US_ETF','SPY','history',
                        'received_unverified',json.dumps({'bars':bars})))

    def ledger(self):
        return ProspectiveLedger(self.dest,provenance='synthetic',clock=lambda:self.now)

    def bridge(self,l,n):
        return MarketLearningBridge(self.market,l,verified_feed='fixture',price_basis='close',bar_time='start',
                                    candidates=((0,5,1),),news=n)

    def test_actual_news_to_delayed_market_evidence_no_duplicate(self):
        self.story()
        self.story(source='syndicated-copy')
        self.story(source='manual',story='manual')
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n,self.bridge(l,n) as b:
            self.assertEqual(n.ingest(self.now),3)
            self.assertEqual(b.tick()['news_scheduled'],1)
            self.now=T+M
            self.capture([(T+M,100)])
            self.assertEqual(b.tick()['news_completed'],0)
        self.now=T+4*M
        self.capture([(T+2*M,101)])
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n,self.bridge(l,n) as b:
            self.assertEqual(n.ingest(self.now),0)
            self.assertEqual(b.tick()['news_completed'],1)
            self.assertEqual(b.tick()['news_completed'],0)
            ref,target,result=l.db.execute('SELECT reference,target,result FROM news_probes').fetchone()
            self.assertEqual(json.loads(ref)['event_at'],_iso(T+M))
            self.assertEqual(json.loads(target)['available_at'],_iso(self.now))
            self.assertEqual(json.loads(result)['observed_return_bp'],'100')
            self.assertEqual(daily_news_summary(l.db,T.date(),T+2*M)['completed'],0)
            self.assertEqual(daily_news_summary(l.db,T.date(),self.now)['completed'],1)

    def test_correction_new_version_and_future_source_clock(self):
        self.story()
        self.now=T+M
        self.story(status='debunked',title='Example claim denied')
        self.story(story='future',published_at=_iso(T+10*M))
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n:
            self.assertEqual(n.ingest(self.now),3)
            self.assertEqual(n.prepare('SPY','fixture','close',None,self.now),2)
            self.assertEqual(n.prepare('SPY','fixture','close',None,self.now),0)
            rows=l.db.execute('SELECT payload FROM news_observations ORDER BY id').fetchall()
            self.assertEqual(json.loads(rows[1][0])['status'],'debunked')
            self.assertFalse(json.loads(rows[2][0])['clock_consistent'])
            self.assertEqual(n.prepare('ABCD','fixture','close',None,self.now),0)

    def test_pending_after_close_and_no_nearest_price(self):
        self.now=datetime(2026,12,21,21,2,tzinfo=timezone.utc)
        self.story()
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n:
            n.ingest(self.now)
            n.prepare('SPY','fixture','close',None,self.now)
            ref,target=l.db.execute('SELECT reference_at,target_at FROM news_probes').fetchone()
            self.assertEqual(ref,'2026-12-22T14:31:00.000000+00:00')
            self.assertEqual(target,'2026-12-22T14:32:00.000000+00:00')
            self.now=datetime(2026,12,22,14,33,tzinfo=timezone.utc)
            self.capture([(self.now,105)])
            with self.bridge(l,n) as b:
                self.assertEqual(b.tick()['news_completed'],0)
                self.assertIsNone(l.db.execute('SELECT result FROM news_probes').fetchone()[0])

    def test_afterhours_and_future_news_not_ingested(self):
        self.now=datetime(2026,12,21,21,2,tzinfo=timezone.utc)
        self.story()
        self.story(seen=self.now+M,story='future')
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n:
            self.assertEqual(n.ingest(self.now),1)
            policy=dict(afterhours_close='20:00',afterhours_codes=['POST'])
            self.assertEqual(n.prepare('SPY','fixture','close',policy,self.now),1)
            kind,ref=l.db.execute('SELECT kind,reference_at FROM news_probes').fetchone()
            self.assertEqual(kind,'afterhours')
            self.assertEqual(ref,_iso(self.now+M))

    def test_expired_source_rows_never_copied(self):
        self.story(seen=datetime(2026,5,1,15,0,tzinfo=timezone.utc))
        self.story()
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n:
            self.assertEqual(n.ingest(self.now),1)
            self.assertEqual(l.db.execute('SELECT COUNT(*) FROM news_observations').fetchone()[0],1)
            self.assertEqual(n.ingest(self.now),0)

    def test_source_retention_and_read_only(self):
        self.story()
        with self.ledger() as l,NewsEvidence(self.news,l,horizon=1) as n:
            n.ingest(self.now)
            n.prepare('SPY','fixture','close',None,self.now)
            with self.assertRaises(sqlite3.OperationalError):
                n.source.execute('DELETE FROM observations')
            self.now=datetime(2027,7,1,tzinfo=timezone.utc)
            n.prune(self.now)
            self.assertEqual(l.db.execute('SELECT COUNT(*) FROM news_probes').fetchone()[0],0)
            self.assertEqual(l.db.execute('SELECT COUNT(*) FROM news_observations').fetchone()[0],0)
            self.assertEqual(n.ingest(self.now),0)


if __name__=='__main__':
    unittest.main()
