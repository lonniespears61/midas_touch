from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from midas_core.probability_learning import LearningKey, RollingTally, score_forecast
from midas_core.prospective_outcome_ledger import Observation, ProspectiveLedger

T = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
M = timedelta(minutes=1)
KEY = LearningKey('SPY','test-feed','close','regular','pooled.v1',15,1)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)/'evidence.sqlite3'
        self.now = T
        self.reference = Observation('SPY','test-feed','close','regular',10,T,T,'100','ref')
        self.model = RollingTally(KEY)
        self.model.advance(10)
        self.model.observe(key=KEY,session=10,reference_at=T-15*M,decision_at=T-15*M,
                           target_at=T,available_at=T,as_of=T,return_bp=10)
        self.forecast = self.model.forecast(session=10,reference_at=T,decision_at=T)

    def ledger(self, provenance='synthetic'):
        return ProspectiveLedger(self.path,provenance=provenance,clock=lambda:self.now)

    def outcome(self, **changes):
        return replace(self.reference,event_at=T+15*M,available_at=T+30*M,
                       price='101',observation_id='target',**changes) if not changes else replace(
                           replace(self.reference,event_at=T+15*M,available_at=T+30*M,
                                   price='101',observation_id='target'),**changes)

    def test_delayed_endpoint_survives_restart_and_scores_original(self):
        with self.ledger() as ledger:
            ident = ledger.record_forecast(self.forecast,self.reference)
            self.now=T+15*M
            self.assertEqual(ledger.coverage(10,as_of=self.now)['awaiting_data'],1)
            with self.assertRaises(ValueError):
                ledger.accept(self.outcome())
        self.now=T+30*M
        with self.ledger() as ledger:
            rows=ledger.accept(self.outcome())
            self.assertEqual(len(rows),1)
            row=rows[0]
            self.assertEqual(row['forecast_id'],ident)
            self.assertEqual(row['forecast']['probabilities'],[1,0,0])
            self.assertEqual(row['observed_return_bp'],'100')
            self.assertEqual(row['brier'],0)
            self.assertEqual(row['target_observation']['event_at'],(T+15*M).isoformat(timespec='microseconds'))
            self.assertEqual(row['target_observation']['available_at'],self.now.isoformat(timespec='microseconds'))
            self.assertEqual(ledger.coverage(10,as_of=T+15*M)['awaiting_data'],1)
            self.assertEqual(ledger.coverage(10,as_of=self.now)['delayed'],1)
            self.assertEqual(ledger.outcomes_since(),rows)
            self.assertEqual(ledger.outcomes_since(row['sequence']),[])
        self.now += M
        with self.ledger() as ledger:
            self.assertEqual(ledger.accept(self.outcome(available_at=self.now)),[])
            self.assertEqual(ledger.record_forecast(self.forecast,self.reference),ident)
            self.assertEqual(len(ledger.outcomes_since()),1)

    def test_wrong_timestamp_or_identity_cannot_grade(self):
        with self.ledger() as ledger:
            ledger.record_forecast(self.forecast,self.reference)
            self.now=T+30*M
            for obs in (self.outcome(event_at=T+16*M),self.outcome(feed='other'),
                        self.outcome(session=11),self.outcome(instrument='QQQ'),
                        self.outcome(price_basis='bid'),self.outcome(session_kind='premarket')):
                self.assertEqual(ledger.accept(obs),[])
            self.assertEqual(ledger.coverage(10,as_of=self.now)['awaiting_data'],1)
            self.assertEqual(len(ledger.accept(self.outcome())),1)

    def test_no_backdated_forecast_or_future_reference(self):
        with self.ledger() as ledger:
            with self.assertRaises(ValueError):
                ledger.record_forecast(self.forecast,replace(self.reference,available_at=T+M))
            self.now=T+15*M
            with self.assertRaises(ValueError):
                ledger.record_forecast(self.forecast,self.reference)
            self.assertEqual(ledger.outcomes_since(),[])

    def test_conflict_cannot_overwrite_forecast_or_grade(self):
        with self.ledger() as ledger:
            ident=ledger.record_forecast(self.forecast,self.reference)
            with self.assertRaises(ValueError):
                ledger.record_forecast(replace(self.forecast,probabilities=(0,1,0)),self.reference)
            self.now=T+30*M
            first=ledger.accept(self.outcome())
            with self.assertRaises(ValueError):
                ledger.accept(self.outcome(price='99'))
            self.assertEqual(ledger.outcomes_since(),first)
            self.assertEqual(first[0]['forecast_id'],ident)

    def test_late_after_window_expiry_still_scores_and_abstention(self):
        model=RollingTally(replace(KEY,method='other.v1'))
        model.advance(10)
        abstention=model.forecast(session=10,reference_at=T,decision_at=T)
        with self.ledger() as ledger:
            ledger.record_forecast(self.forecast,self.reference)
            ledger.record_forecast(abstention,self.reference)
            self.now=T+timedelta(days=3)
            self.model.advance(11)
            rows=ledger.accept(self.outcome(available_at=self.now,price='99'))
            self.assertEqual({x['status'] for x in rows},{'scored','abstained'})
            self.assertEqual({x['direction'] for x in rows},{'down'})
            scored=next(x for x in rows if x['status']=='scored')
            self.assertEqual(scored['brier'],score_forecast(self.forecast,-100)['brier'])
            self.assertEqual(scored['brier'],2)
            self.assertEqual(ledger.coverage(10,as_of=self.now)['scored'],1)

    def test_provenance_and_clock_are_persistent(self):
        with self.ledger() as ledger:
            ledger.record_forecast(self.forecast,self.reference)
        with self.assertRaises(ValueError):
            self.ledger('forward_observation')
        self.now=T-M
        with self.ledger() as ledger:
            with self.assertRaises(ValueError):
                ledger.record_forecast(self.forecast,self.reference)

    def test_reject_bad_probability_and_pending_is_not_failure(self):
        with self.ledger() as ledger:
            with self.assertRaises(ValueError):
                ledger.record_forecast(replace(self.forecast,probabilities=(.4,.4,.4)),self.reference)
            ledger.record_forecast(self.forecast,self.reference)
            self.assertEqual(ledger.coverage(10,as_of=T)['awaiting_target'],1)
            self.assertEqual(ledger.coverage(10,as_of=T)['scored'],0)


if __name__=='__main__':
    unittest.main()
