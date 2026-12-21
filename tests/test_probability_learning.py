from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from midas_core.probability_learning import LearningKey, RollingTally

T = datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc)
KEY = LearningKey('SPY', 'test', 'close', 'regular', 'direction.v1', 1, 2)


class RollingTallyTests(unittest.TestCase):
    def setUp(self):
        self.model = RollingTally(KEY)
        self.model.advance(10)

    def record(self, session, index, value, **changes):
        ref = T + timedelta(days=session-10, minutes=index)
        target = ref + timedelta(minutes=1)
        args = dict(key=KEY, session=session, reference_at=ref, decision_at=ref,
                    target_at=target, available_at=target, as_of=target, return_bp=value)
        args.update(changes)
        return self.model.observe(**args)

    def test_incremental_estimate_and_expiry(self):
        self.assertEqual(self.model.estimate()['status'], 'insufficient_data')
        self.record(10, 0, 2); self.record(10, 1, -4); self.record(10, 2, 0)
        self.assertEqual(self.model.estimate()['probabilities'], dict(up=1/3, down=1/3, unchanged=1/3))
        self.model.advance(11); self.record(11, 0, 6)
        self.assertEqual(self.model.estimate()['probabilities']['up'], .5)
        self.model.advance(12)
        self.assertEqual(self.model.estimate()['n'], 1)
        self.assertEqual(self.model.estimate()['mean_abs_bp'], 6)
        self.model.advance(13)
        self.assertEqual(self.model.estimate()['status'], 'insufficient_data')

    def test_duplicate_and_conflict(self):
        self.assertTrue(self.record(10, 0, 2))
        self.assertFalse(self.record(10, 0, 2))
        with self.assertRaises(ValueError): self.record(10, 0, -2)
        self.assertEqual(self.model.estimate()['n'], 1)

    def test_invalid_identity_and_time(self):
        for changes in (dict(key=replace(KEY, method='other')), dict(as_of=T),
                        dict(target_at=T), dict(decision_at=T+timedelta(minutes=1)),
                        dict(return_bp='NaN')):
            with self.assertRaises(ValueError): self.record(10, 0, 1, **changes)
        self.assertEqual(self.model.estimate()['n'], 0)
        with self.assertRaises(ValueError): self.model.advance(9)

    def test_late_retained_session_and_expired(self):
        self.model.advance(11); self.record(11, 0, 4)
        self.record(10, 0, -4, as_of=T+timedelta(days=1, minutes=2))
        self.assertEqual(self.model.estimate()['n'], 2)
        self.model.advance(12)
        with self.assertRaises(ValueError): self.record(10, 1, 1)
        self.assertEqual(self.model.estimate()['n'], 1)

    def test_replay_matches_batch(self):
        for session in range(10, 20):
            self.model.advance(session)
            for i, v in enumerate((session, -session, 0)):
                self.record(session, i, v)
        self.assertEqual(self.model.estimate()['n'], 6)
        self.assertAlmostEqual(self.model.estimate()['mean_abs_bp'], (18+18+19+19)/6)


    def test_abstention_learns_and_duplicate_is_not_scored(self):
        f = self.model.forecast(session=10, reference_at=T, decision_at=T)
        args = dict(key=KEY, session=10, target_at=f.target_at,
                    available_at=f.target_at, as_of=f.target_at, return_bp=3)
        self.assertIsNone(f.probabilities)
        self.assertEqual(self.model.learn(f, **args)['status'], 'abstained')
        self.assertEqual(self.model.learn(f, **args)['status'], 'duplicate')
        self.assertEqual(self.model.estimate()['n'], 1)

    def test_competing_methods_score_same_outcome_before_learning(self):
        models = [self.model, RollingTally(replace(KEY, method='other.v1', window_sessions=5))]
        forecasts = []
        for model, value in zip(models, (2, -2)):
            model.advance(10)
            model.observe(key=model.key, session=10, reference_at=T, decision_at=T,
                          target_at=T+timedelta(minutes=1), available_at=T+timedelta(minutes=1),
                          as_of=T+timedelta(minutes=1), return_bp=value)
            forecasts.append(model.forecast(session=10, reference_at=T+timedelta(minutes=1),
                                            decision_at=T+timedelta(minutes=1)))
        scores = [model.learn(f, key=model.key, session=10, target_at=f.target_at,
                             available_at=f.target_at, as_of=f.target_at, return_bp=-4)
                  for model, f in zip(models, forecasts)]
        self.assertEqual([x['brier'] for x in scores], [2, 0])
        self.assertEqual([x['magnitude_error_bp'] for x in scores], [2, 2])
        self.assertEqual(forecasts[0].probabilities, (1, 0, 0))
        self.assertEqual(models[0].estimate()['probabilities']['down'], .5)

    def test_outcome_alignment_and_no_lookahead(self):
        f = self.model.forecast(session=10, reference_at=T, decision_at=T)
        args = dict(key=KEY, session=10, target_at=f.target_at,
                    available_at=f.target_at, as_of=f.target_at, return_bp=1)
        for changes in (dict(key=replace(KEY, method='wrong')), dict(target_at=T), dict(as_of=T)):
            with self.assertRaises(ValueError): self.model.learn(f, **(args | changes))
        self.assertEqual(self.model.estimate()['n'], 0)
        self.model.learn(f, **args)
        with self.assertRaises(ValueError):
            self.model.forecast(session=10, reference_at=T, decision_at=T)
        with self.assertRaises(ValueError): self.record(10, -1, 2)
        self.assertEqual(self.model.estimate()['n'], 1)


if __name__ == '__main__': unittest.main()
