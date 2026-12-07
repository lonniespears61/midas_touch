import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from midas_core.forward_observation import observe, ROOT

class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,7,15,0,1,tzinfo=timezone.utc)
        start = self.now.replace(second=0) - timedelta(minutes=5)
        self.story = dict(destination="Carnac", freshness_status="fresh", freshness_window_hours=12,
                          observed_at=start.isoformat(), published_at=start.isoformat(), observation_id=1,
                          story_id="story", title="Federal Reserve rate cut", affected_symbols=["SPY"])
        self.market = dict(symbol="SPY", received_at=self.now.isoformat(), delay_minutes=0,
            bars=[dict(timestamp=(start+timedelta(minutes=i)).isoformat(), open=500+i, close=501+i,
                       low=499+i, high=502+i, volume=20) for i in range(5)])
        self.rules=json.loads((ROOT/"agents/04-carnac/rules.json").read_text())

    def run_obs(self):
        return observe([self.story],self.market,self.now,self.rules,provenance="synthetic")

    def test_alignment_is_only_hypothetical(self):
        r=self.run_obs()
        self.assertEqual(r["hypothetical_direction"],"up")
        self.assertEqual(r["decision"]["input_ids"], [r["prediction"]["prediction_id"],r["jones"]["id"]])
        self.assertEqual(r["decision"]["action"], "do_nothing")
        self.assertFalse(r["order_authorized"])

    def test_no_lookahead_or_stale_replay(self):
        self.story["observed_at"]=(self.now+timedelta(seconds=1)).isoformat()
        self.assertEqual(self.run_obs()["prediction"]["direction"],"no prediction")
        self.market["bars"].pop(1)
        self.assertIsNone(self.run_obs()["jones"])
        self.market["received_at"]=(self.now+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):
            self.run_obs()

    def test_delayed_quotes_and_expired_source_stay_labeled(self):
        self.market["delay_minutes"]=15
        self.story["published_at"]=(self.now-timedelta(hours=14)).isoformat()
        r=self.run_obs()
        self.assertEqual(r["prediction"]["direction"],"no prediction")
        self.assertIn("delayed",r["decision"]["reason"])
