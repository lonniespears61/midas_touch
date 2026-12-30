import json
import unittest
from research.learn_news_outcomes import summarize


def sample():
    ref=dict(event_at='2026-12-28T15:01:00+00:00', available_at='2026-12-28T15:01:02+00:00',
             observation_id='ref', price='100', session=1, market=['SPY','feed','trade','regular'])
    target=dict(ref,event_at='2026-12-28T15:16:00+00:00',available_at='2026-12-28T15:16:02+00:00',
                observation_id='target',price='101')
    return dict(reference=json.dumps(ref),target=json.dumps(target),
                result=json.dumps(dict(status='descriptive_only',direction='up',observed_return_bp='100')),
                reference_at=ref['event_at'],target_at=target['event_at'],
                evaluated_at='2026-12-28T15:16:03+00:00',seen_at='2026-12-28T15:00:00+00:00',
                ingested_at='2026-12-28T15:00:01+00:00',scheduled_at='2026-12-28T15:00:02+00:00',
                news=json.dumps(dict(source='feed',status='reported')),kind='regular')


class NewsOutcomeResearchTests(unittest.TestCase):
    def test_shared_outcome_is_not_independent_support(self):
        result=summarize([sample(),sample()])
        self.assertEqual(result['counts']['prospectively_scheduled_completed'],2)
        self.assertEqual(result['unique_endpoint_windows'],1)
        self.assertEqual(result['mean_return_bp'],100)
        self.assertFalse(result['predictive_improvement_verified'])

    def test_retrospective_scheduling_excluded(self):
        row=sample();row['scheduled_at']='2026-12-28T15:20:00+00:00'
        result=summarize([row])
        self.assertEqual(result['counts']['completed_not_prospectively_scheduled'],1)
        self.assertEqual(result['unique_endpoint_windows'],0)

    def test_future_endpoint_rejected(self):
        row=sample();row['evaluated_at']='2026-12-28T15:10:00+00:00'
        with self.assertRaises(ValueError):summarize([row])

    def test_unresolved_not_success(self):
        row=sample();row['result']=None
        result=summarize([row]);self.assertEqual(result['counts']['unresolved'],1)
        self.assertIsNone(result['mean_return_bp'])
