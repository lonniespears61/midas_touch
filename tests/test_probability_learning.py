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


if __name__ == '__main__': unittest.main()
