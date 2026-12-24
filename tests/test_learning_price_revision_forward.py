"""A later price-only revision must not stall observation-only learning."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing

from midas_core.market_learning_bridge import MarketLearningBridge
from midas_core.prospective_outcome_ledger import ProspectiveLedger, Observation, _iso
from dataclasses import replace

T=datetime(2026,12,21,15,0,tzinfo=timezone.utc)
M=timedelta(minutes=1)

class RevisionTests(unittest.TestCase):
    def test_revised_target_keeps_first_grade_and_next_target_is_learned(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'capture.db'
            dest=Path(folder)/'learning.db'
            now=T
            with closing(sqlite3.connect(source)) as db:
                db.execute('CREATE TABLE captures (received TEXT,category TEXT,symbol TEXT,kind TEXT,status TEXT,payload TEXT)')
                db.commit()
                def capture(minute,rows):
                    bars=[dict(time=(T+(end-1)*M).isoformat(),open=str(p),high=str(p),low=str(p),close=str(p),volume=1,trading_sessions='RTH') for end,p in rows]
                    db.execute('INSERT INTO captures VALUES (?,?,?,?,?,?)',(_iso(T+minute*M),'US_ETF','SPY','history','received_unverified',json.dumps({'bars':bars})))
                    db.commit()
                capture(0,[(-1,99),(0,100)])
                with ProspectiveLedger(dest,provenance='synthetic',clock=lambda:now) as l, MarketLearningBridge(source,l,verified_feed='fixture',price_basis='close',bar_time='start',candidates=((0,5,1),(1,5,1))) as b:
                    self.assertEqual(b.tick()['issued'],2)
                    now=T+M
                    capture(1,[(0,100),(1,101)])
                    self.assertEqual(b.tick()['graded'],2)
                    first=l.outcomes_since()
                    now=T+2*M
                    capture(2,[(0,100),(1,100.5),(2,102)])
                    report=b.tick()
                    self.assertEqual(report['graded'],2)
                    self.assertEqual(report['learned'],2)
                    self.assertEqual(l.outcomes_since()[:2],first)
                    self.assertEqual(len(l.outcomes_since()),4)
                    self.assertEqual(b.tick()['graded'],0)
                    old=first[0]['target_observation']
                    obs=Observation(*old['market'],old['session'],datetime.fromisoformat(old['event_at']),now,'99',old['observation_id'])
                    with self.assertRaisesRegex(ValueError,'Conflicting endpoint'):
                        l.accept(obs)
                    with self.assertRaisesRegex(ValueError,'Conflicting endpoint'):
                        l.accept(replace(obs,observation_id='wrong'),keep_first_on_price_revision=True)
                    with self.assertRaisesRegex(ValueError,'Conflicting endpoint'):
                        l.accept(replace(obs,available_at=datetime.fromisoformat(old['available_at'])),keep_first_on_price_revision=True)
                    self.assertEqual(l.accept(obs,keep_first_on_price_revision=True),[])
                    self.assertEqual(l.outcomes_since()[:2],first)

if __name__=='__main__':
    unittest.main()
