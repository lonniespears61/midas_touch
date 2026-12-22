from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest

from midas_core.market_learning_bridge import MarketLearningBridge,current_session
from midas_core.prospective_outcome_ledger import ProspectiveLedger,_iso
from midas_core.probability_learning import LearningKey

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source=Path(self.folder.name)/'source.sqlite3'
        self.dest=Path(self.folder.name)/'learn.sqlite3'
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('CREATE TABLE captures (received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))')
        self.now=T

    def capture(self,minute,rows,status='received_unverified'):
        received=T+minute*M
        bars=[dict(time=(T+(end-1)*M).isoformat(),open=str(p),high=str(p),low=str(p),
                   close=str(p),volume=100,trading_sessions='RTH') for end,p in rows]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('INSERT INTO captures VALUES (?,?,?,?,?,?)',
                       (_iso(received),'US_ETF','SPY','history',status,json.dumps({'bars':bars})))

    def ledger(self):
        return ProspectiveLedger(self.dest,provenance='synthetic',clock=lambda:self.now)

    def bridge(self,ledger,**kw):
        return MarketLearningBridge(self.source,ledger,**(dict(verified_feed='fixture',
                                    price_basis='close',bar_time='start',candidates=((0,5,1),(1,5,1)))|kw))

    def test_actual_collector_shape_to_forecast_and_delayed_learning_after_restart(self):
        self.capture(0,[(-1,99),(0,100),(1,999)])
        with self.ledger() as l,self.bridge(l) as b:
            self.assertEqual(b.tick()['issued'],2)
            self.assertEqual(b.tick()['issued'],0)
            self.assertEqual(l.coverage(current_session(T),as_of=T)['awaiting_target'],2)
        self.now=T+3*M
        self.capture(3,[(1,101),(2,102),(3,103)])
        with self.ledger() as l,self.bridge(l) as b:
            report=b.tick()
            self.assertEqual((report['graded'],report['learned'],report['issued']),(2,2,2))
            rows=l.outcomes_since()
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]['observed_return_bp'],'100')
            self.assertEqual(rows[0]['target_observation']['event_at'],_iso(T+M))
            self.assertEqual(rows[0]['target_observation']['available_at'],_iso(self.now))
            self.assertEqual(l.coverage(current_session(T),as_of=self.now)['delayed'],2)
            key=LearningKey('SPY','fixture','close','regular','lookback=0;window=5;session_gap.v1:pooled',1,5)
            self.assertEqual(b.learning.estimate(key)['probabilities']['up'],1)
            saved=[json.loads(x[0]) for x in l.db.execute('SELECT payload FROM forecasts WHERE target_at=?',(_iso(T+4*M),))]
            self.assertEqual(len(saved),2)
            self.assertTrue(all(f['probabilities']==[1,0,0] for f in saved))
            self.assertEqual(b.tick()['learned'],0)

    def test_stale_bars_and_gaps_do_not_create_retrospective_forecasts(self):
        self.now=T+10*M
        self.capture(10,[(1,100),(2,101)])
        with self.ledger() as l,self.bridge(l) as b:
            self.assertEqual(b.tick()['issued'],0)
            self.now+=M
            self.capture(11,[(9,100),(11,101)])
            r=b.tick()
            self.assertEqual(r['issued'],0)
            self.assertEqual(r['warmup'],2)

    def test_repeated_bars_do_not_change_original_or_grade_twice(self):
        self.capture(0,[(-1,99),(0,100)])
        with self.ledger() as l,self.bridge(l) as b:
            self.assertEqual(b.tick()['issued'],2)
            self.now=T+M
            self.capture(1,[(-1,99),(0,100),(1,101)])
            self.assertEqual(b.tick()['graded'],2)
            self.now=T+2*M
            self.capture(2,[(0,100),(1,101),(2,102)])
            self.assertEqual(b.tick()['graded'],2)
            self.assertEqual(len(l.outcomes_since()),4)

    def test_early_close_target_not_crossed(self):
        close=datetime(2026,11,27,18,0,tzinfo=timezone.utc)
        self.now=close-M
        with closing(sqlite3.connect(self.source)) as db, db:
            bars=[dict(time=(close-i*M).isoformat(),open=100,high=100,low=100,close=100,
                       volume=1,trading_sessions='RTH') for i in (3,2)]
            db.execute('INSERT INTO captures VALUES (?,?,?,?,?,?)',
                       (_iso(self.now),'US_ETF','SPY','history','received_unverified',json.dumps({'bars':bars})))
        with self.ledger() as l,self.bridge(l,candidates=((0,5,5),)) as b:
            self.assertEqual(b.tick()['issued'],0)

    def test_source_schema_and_identity_require_explicit_reconciliation(self):
        with self.ledger() as l:
            with self.bridge(l):
                pass
            with self.assertRaises(ValueError):
                self.bridge(l,verified_feed='other')

    def test_missing_source_and_failed_capture_do_not_invent_data(self):
        with self.ledger() as l:
            with self.assertRaises(FileNotFoundError):
                MarketLearningBridge(self.source.with_name('missing.db'),l,
                                     verified_feed='fixture',price_basis='close',bar_time='start')
            self.capture(0,[],status='history_failed')
            with self.bridge(l) as b:
                r=b.tick()
                self.assertEqual(r['failed_captures'],1)
                self.assertEqual(r['issued'],0)


if __name__=='__main__':
    unittest.main()
