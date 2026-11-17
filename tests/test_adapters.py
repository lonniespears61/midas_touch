import unittest
from midas_core.adapters import carnac_records, cronkite_records, jones_record
from midas_core.evaluation import validate_records
from midas_core.replay import build


class AdapterTests(unittest.TestCase):
    def test_cronkite_to_carnac_lineage(self):
        source=[{"observation_id":1,"observed_at":"2026-11-17T10:00:00Z","destination":"Carnac","story_id":"s1"}]
        prediction=[{"prediction_id":"p1","observation_ids":[1],"input_observed_at":"2026-11-17T10:00:00Z",
                     "rules_version":"c1","decision":"prediction","direction":"up","confidence":50,
                     "rules_fired":[{"rule_id":"r1"}]}]
        rows=cronkite_records(source,"cronkite-v1")+carnac_records(prediction)
        self.assertTrue(validate_records(rows))
        self.assertEqual(rows[1]["input_ids"],["cronkite:1"])

    def test_jones_record_is_stable_and_traceable(self):
        report={"symbol":"SPY","source":"fixture","timeframe_agreement":"up",
                "timeframes":[{"last_timestamp":"2026-11-17T10:05:00Z"}]}
        first=jones_record(report); second=jones_record(report)
        self.assertEqual(first["id"],second["id"])
        self.assertTrue(validate_records([first]))

    def test_replay_builds_all_three_agents(self):
        source=[{"observation_id":1,"observed_at":"2026-11-17T10:00:00Z","destination":"Carnac"}]
        prediction=[{"prediction_id":"p1","observation_ids":[1],"input_observed_at":"2026-11-17T10:00:00Z",
                     "rules_version":"c1","decision":"prediction","direction":"up","confidence":50,"rules_fired":[]}]
        report={"symbol":"SPY","source":"fixture","timeframe_agreement":"up",
                "timeframes":[{"last_timestamp":"2026-11-17T10:05:00Z"}]}
        rows=build(source,prediction,[report],"cronkite-v1")
        self.assertEqual([row["agent"] for row in rows],["Cronkite","Carnac","Mr. Jones"])

if __name__=="__main__": unittest.main()

