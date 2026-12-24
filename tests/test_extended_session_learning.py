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
from midas_core.ben_daily_learning_review import review
from midas_core.equity_learning_sessions import equity_windows

T=datetime(2026,12,21,21,2,tzinfo=timezone.utc)
M=timedelta(minutes=1)
POLICY=dict(premarket_open='04:00',premarket_codes=['PRE'],
            afterhours_close='20:00',afterhours_codes=['POST'])


class ExtendedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source=Path(self.tmp.name)/'source.sqlite3'
        self.dest=Path(self.tmp.name)/'learning.sqlite3'
        self.now=T
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('CREATE TABLE captures (received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT,PRIMARY KEY(received,category,symbol,kind))')

    def capture(self,symbol,category,rows):
        bars=[dict(time=(at-M).isoformat(),open=str(p),high=str(p),low=str(p),
                   close=str(p),volume=10,trading_sessions=label) for at,p,label in rows]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute('INSERT INTO captures VALUES (?,?,?,?,?,?)',
                (_iso(self.now),category,symbol,'history','received_unverified',json.dumps({'bars':bars})))

    def ledger(self):
        return ProspectiveLedger(self.dest,provenance='synthetic',clock=lambda:self.now)

    def bridge(self,l,symbol='ABCD',category='US_STOCK',policy=POLICY):
        return MarketLearningBridge(self.source,l,verified_feed='fixture',price_basis='close',
                 bar_time='start',instrument=symbol,category=category,session_policy=policy,
                 candidates=((0,5,1),))

    def test_afterhours_learning_isolated_across_instruments_and_restart(self):
        for symbol,category in [('ABCD','US_STOCK'),('SPY','US_ETF')]:
            self.capture(symbol,category,[(T-M,100,'POST'),(T,101,'POST')])
        with self.ledger() as l,self.bridge(l) as a,self.bridge(l,'SPY','US_ETF') as s:
            self.assertEqual(a.tick()['issued'],1)
            self.assertEqual(s.tick()['issued'],1)
        self.now=T+3*M
        self.capture('ABCD','US_STOCK',[(T+M,102,'POST'),(T+2*M,102,'POST'),(self.now,103,'POST')])
        self.capture('SPY','US_ETF',[(T+M,100,'POST'),(T+2*M,100,'POST'),(self.now,99,'POST')])
        with self.ledger() as l,self.bridge(l) as a,self.bridge(l,'SPY','US_ETF') as s:
            self.assertEqual(a.tick()['graded'],1)
            self.assertEqual(s.tick()['graded'],1)
            key=LearningKey('ABCD','fixture','close','afterhours','lookback=0;window=5;session_gap.v1:pooled',1,5)
            self.assertEqual(a.learning.estimate(key)['probabilities']['up'],1)
            other=LearningKey('SPY','fixture','close','afterhours',key.method,1,5)
            self.assertEqual(s.learning.estimate(other)['probabilities']['down'],1)
            self.assertEqual(a.tick()['graded'],0)
            self.assertEqual(l.coverage(current_session(T),as_of=self.now)['delayed'],2)
        r=review(self.dest,T.date(),clock=lambda:self.now)
        self.assertEqual(r['session_coverage']['afterhours']['issued'],4)
        self.assertEqual(r['status'],'session_in_progress')

    def test_no_cross_session_pattern(self):
        self.now=T-M
        self.capture('ABCD','US_STOCK',[(T-2*M,100,'RTH'),(T-M,101,'POST')])
        with self.ledger() as l,self.bridge(l) as a:
            self.assertEqual(a.tick()['issued'],0)
            self.assertEqual(a.learning.estimate(LearningKey('ABCD','fixture','close','afterhours',
                'lookback=0;window=5;session_gap.v1:pooled',1,5))['n'],0)

    def test_premarket_requires_verified_policy_and_labels(self):
        self.now=datetime(2026,12,21,13,0,tzinfo=timezone.utc)
        self.capture('ABCD','US_STOCK',[(self.now-M,100,'PRE'),(self.now,101,'PRE')])
        with self.ledger() as l,self.bridge(l,policy=None) as a:
            self.assertEqual(a.tick()['issued'],0)
        self.now+=M
        self.capture('ABCD','US_STOCK',[(self.now-M,101,'PRE'),(self.now,102,'PRE')])
        with self.ledger() as l,self.bridge(l) as a:
            self.assertEqual(a.tick()['issued'],1)
        self.assertNotIn('afterhours',equity_windows(datetime(2026,11,27).date(),POLICY))
        special={**POLICY,'special_dates':{'2026-11-27':dict(afterhours_close='17:00',afterhours_codes=['POST'])}}
        self.assertIn('afterhours',equity_windows(datetime(2026,11,27).date(),special))

    def test_afterhours_target_cannot_cross_verified_close(self):
        self.now=datetime(2026,12,22,0,59,tzinfo=timezone.utc)
        self.capture('ABCD','US_STOCK',[(self.now-M,100,'POST'),(self.now,101,'POST')])
        with self.ledger() as l:
            with MarketLearningBridge(self.source,l,verified_feed='fixture',price_basis='close',
                bar_time='start',instrument='ABCD',category='US_STOCK',session_policy=POLICY,
                candidates=((0,5,5),)) as a:
                self.assertEqual(a.tick()['issued'],0)

    def test_migrate_legacy_spy_cursor_without_rescanning(self):
        self.capture('SPY','US_ETF',[(T-M,100,'POST'),(T,101,'POST')])
        with self.ledger() as l:
            with l.db:
                l.db.execute('CREATE TABLE market_learning_bridge(singleton INTEGER PRIMARY KEY,configuration TEXT,received_cursor TEXT)')
                config=json.dumps(dict(source=str(self.source.resolve()),feed='fixture',basis='close',bar_time='start'),
                                  sort_keys=True,separators=(',',':'))
                l.db.execute('INSERT INTO market_learning_bridge VALUES(1,?,?)',(config,_iso(T)))
            with self.bridge(l,'SPY','US_ETF') as s:
                self.assertEqual(s.tick()['captures'],0)


if __name__=='__main__':
    unittest.main()
