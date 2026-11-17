import unittest
from datetime import datetime, timedelta, timezone
from jones import analyze, resample, validate_candles

def candles(count=30, direction=1):
    start = datetime(2026, 11, 16, 14, 30, tzinfo=timezone.utc)
    rows = []
    price = 100.0
    for i in range(count):
        open_price = price
        price += direction * 0.1
        rows.append({
            'timestamp': (start + timedelta(minutes=i)).isoformat(),
            'open': open_price,
            'high': max(open_price, price) + 0.05,
            'low': min(open_price, price) - 0.05,
            'close': price,
            'volume': 1000 + i * 10
        })
    return rows

class Tests(unittest.TestCase):
    def payload(self, rows=None):
        return {'symbol': 'SPY', 'candles': rows or candles(), 'market_status': 'open',
                'source': 'test fixture', 'source_delay_seconds': 0, 'implied_volatility': 0.22}

    def test_one_three_five_minute_views(self):
        report = analyze(self.payload())
        self.assertEqual([v['timeframe_minutes'] for v in report['timeframes']], [1, 3, 5])
        self.assertEqual(len(resample(candles(), 3)), 10)
        self.assertEqual(len(resample(candles(), 5)), 6)

    def test_uptrend_agreement(self):
        report = analyze(self.payload())
        self.assertEqual(report['timeframe_agreement'], 'up')
        self.assertTrue(all(v['trend'] == 'up' for v in report['timeframes']))

    def test_bollinger_is_observation(self):
        report = analyze(self.payload())
        for view in report['timeframes']:
            band = view['bollinger']
            self.assertEqual(band['standard_deviations'], 2)
            self.assertIn('not a buy or sell signal', band['note'])

    def test_vwap_relative_volume_and_levels(self):
        report = analyze(self.payload())
        one = report['timeframes'][0]
        self.assertIsNotNone(one['vwap'])
        self.assertIsNotNone(one['relative_volume'])
        self.assertIsNotNone(one['support'])
        self.assertIsNotNone(one['resistance'])

    def test_no_trade_decision_fields(self):
        report = analyze(self.payload())
        forbidden = {'decision', 'trade', 'order', 'quantity', 'strike', 'expiration', 'buy', 'sell'}
        self.assertTrue(forbidden.isdisjoint(report))
        self.assertEqual(report['mode'], 'read-only observation')

    def test_boaz_candidates_are_measurements_not_rules(self):
        report = analyze(self.payload(candles(240)))
        for view in report['timeframes']:
            candidate = view['boaz_candidates']
            self.assertTrue(candidate['candidate_only'])
            self.assertIn('votes', candidate)

    def test_unfinished_larger_bar_is_excluded(self):
        self.assertEqual(len(resample(candles(31), 5)), 6)

    def test_invalid_candles_rejected(self):
        rows = candles(2)
        rows[1]['timestamp'] = rows[0]['timestamp']
        with self.assertRaises(ValueError):
            validate_candles(rows)

if __name__ == '__main__':
    unittest.main()
