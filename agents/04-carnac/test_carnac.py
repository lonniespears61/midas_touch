import json
import unittest
from pathlib import Path
from carnac import predict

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
        self.assertEqual(p['decision'], 'no-clear-prediction')
        self.assertEqual(p['confidence'], 0)

    def test_conflicting_rules_refuse_prediction(self):
        p = predict(record('Peace talks continue as military strike begins'), RULES)
        self.assertEqual(p['decision'], 'no-clear-prediction')
        self.assertEqual(p['direction'], 'unclear')

    def test_direction_without_symbol_refuses_prediction(self):
        p = predict(record('Small private firm CEO resigns'), RULES)
        self.assertEqual(p['decision'], 'no-clear-prediction')

    def test_does_not_emit_trade_instruction(self):
        p = predict(record('Hot CPI report raises fears of rate hikes'), RULES)
        forbidden = {'trade', 'option', 'quantity', 'strike', 'expiration', 'order'}
        self.assertTrue(forbidden.isdisjoint(p))

if __name__ == '__main__':
    unittest.main()
