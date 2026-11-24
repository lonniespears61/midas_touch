import json
import unittest
import tempfile
from pathlib import Path
from carnac import predict, run

RULES = json.loads((Path(__file__).parent / 'rules.json').read_text())

def record(title, **changes):
    base = {
        'story_id': 'story-1', 'content_hash': 'hash-1', 'observation_id': 1,
        'title': title, 'excerpt': '', 'destination': 'Carnac',
        'affected_symbols': [], 'status': 'reported', 'source_name': 'Test',
        'freshness_age_hours': 1
    }
    base.update(changes)
    return base

class Tests(unittest.TestCase):
    def test_steady_requires_affirmative_evidence(self):
        result = predict(record("SPY expected to trade sideways"), RULES)
        self.assertEqual((result["decision"], result["direction"], result["symbols"]),
                         ("prediction", "hold steady", ["SPY"]))
        conflict = predict(record("SPY expected to trade sideways despite hot CPI"), RULES)
        self.assertEqual(conflict["direction"], "no prediction")

    def test_president_war_escalation_predicts_spy_down(self):
        p = predict(record('President Trump says the war may escalate'), RULES)
        self.assertEqual((p['decision'], p['direction']), ('prediction', 'down'))
        self.assertIn('SPY', p['symbols'])
        self.assertIn('escalation', [r['rule_id'] for r in p['rules_fired']])

    def test_peace_talks_predict_spy_up(self):
        p = predict(record('President Trump says peace talks are advancing'), RULES)
        self.assertEqual((p['direction'], p['symbols']), ('up', ['SPY']))

    def test_company_crisis_uses_company_symbol(self):
        p = predict(record('Nvidia CEO resigns amid criminal investigation',
                           affected_symbols=['NVDA'], status='unverified'), RULES)
        self.assertEqual(p['direction'], 'down')
        self.assertIn('NVDA', p['symbols'])
        self.assertLess(p['confidence'], RULES['review_confidence_cap'])
        self.assertIn('not confirmed', p['invalidation_conditions'][0])

    def test_no_direction_is_explicit(self):
        p = predict(record('President Trump heads to China for talks'), RULES)
        self.assertEqual(p['decision'], 'no prediction')
        self.assertEqual(p['confidence'], 0)

    def test_conflicting_rules_refuse_prediction(self):
        p = predict(record('Peace talks continue as military strike begins'), RULES)
        self.assertEqual(p['decision'], 'no prediction')
        self.assertEqual(p['direction'], 'no prediction')

    def test_direction_without_symbol_refuses_prediction(self):
        p = predict(record('Small private firm CEO resigns'), RULES)
        self.assertEqual(p['decision'], 'no prediction')

    def test_government_access_restriction(self):
        p = predict(record(
            'Trump administration moved to limit countries from providing Chinese companies remote access to Nvidia AI chips',
            affected_symbols=['NVDA'], status='unverified'), RULES)
        self.assertEqual((p['decision'], p['direction']), ('prediction', 'down'))
        self.assertIn('government_market_access_restriction', [r['rule_id'] for r in p['rules_fired']])

    def test_duplicate_story_is_one_prediction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = [
                record('Nvidia CEO resigns', story_id='same', observation_id=1, source_name='A', affected_symbols=['NVDA']),
                record('Nvidia CEO resigns', story_id='same', observation_id=2, source_name='B', affected_symbols=['NVDA'])]
            input_path = root / 'input.jsonl'
            input_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            predictions = run(input_path, root / 'out', Path(__file__).parent / 'rules.json')
            self.assertEqual(len(predictions), 1)
            self.assertEqual(predictions[0]['input_record_count'], 2)
            self.assertEqual(predictions[0]['observation_ids'], [1, 2])

    def test_does_not_emit_trade_instruction(self):
        p = predict(record('Hot CPI report raises fears of rate hikes'), RULES)
        forbidden = {'trade', 'option', 'quantity', 'strike', 'expiration', 'order'}
        self.assertTrue(forbidden.isdisjoint(p))

if __name__ == '__main__':
    unittest.main()
