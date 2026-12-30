import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from research.learn_paired_feedback import evaluate


class PairedResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.sqlite3'
        self.db=sqlite3.connect(self.path);self.addCleanup(self.db.close)
        self.db.executescript('CREATE TABLE forecasts(id TEXT,recorded_at TEXT,target_at TEXT,payload TEXT);'
                             'CREATE TABLE outcomes(forecast_id TEXT,evaluated_at TEXT,payload TEXT);')

    def add(self,lookback,reference='ref',late=False):
        key=dict(instrument='SPY',feed='feed',price_basis='trade',session_kind='afterhours',
                 horizon_minutes=1,window_sessions=20,method=f'lookback={lookback};other')
        target='2026-12-29T00:01:00+00:00';decision='2026-12-29T00:00:00+00:00'
        p=[.2,.3,.5] if lookback else [.1,.1,.8]
        score=sum((v-int(i==2))**2 for i,v in enumerate(p))
        f=dict(key=key,probabilities=p,reference=dict(observation_id=reference,available_at=target if late else decision),
               decision_at=decision,target_at=target,session=1,n=5)
        o=dict(status='scored',direction='unchanged',brier=score,evaluated_at=target,
               target_observation=dict(observation_id='target',event_at=target,available_at=target))
        self.db.execute('INSERT INTO forecasts VALUES(?,?,?,?)',(str(lookback),decision,target,json.dumps(f)))
        self.db.execute('INSERT INTO outcomes VALUES(?,?,?)',(str(lookback),target,json.dumps(o)));self.db.commit()

    def test_unchanged_score_and_eastern_session(self):
        self.add(0);self.add(1)
        result,_=evaluate(self.path,'2026-12-30')
        self.assertEqual(result['pairs'],1)
        self.assertEqual(result['days'][0]['day'],'2026-12-28')
        self.assertAlmostEqual(result['mean_difference'],.32)

    def test_mismatched_observations_excluded(self):
        self.add(0);self.add(1,reference='different')
        result,_=evaluate(self.path,'2026-12-30')
        self.assertEqual(result['pairs'],0)
        self.assertEqual(result['excluded']['different_observations'],1)

    def test_reference_unavailable_at_prediction_rejected(self):
        self.add(0,late=True)
        with self.assertRaises(ValueError):evaluate(self.path,'2026-12-30')
