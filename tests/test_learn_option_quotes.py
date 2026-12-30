import unittest
from research.learn_option_quotes import Quote,MINUTE,analyze


class OptionResearchTests(unittest.TestCase):
    def test_spread_is_paid_and_no_fill_is_invented(self):
        rows=[Quote(i*MINUTE,100_000_000,110_000_000) for i in range(5)]
        r=analyze({'same-contract':rows})
        self.assertEqual(r['totals']['all_pairs']['n'],4)
        self.assertEqual(r['totals']['all_pairs']['positive'],0)
        self.assertEqual(r['totals']['all_pairs']['gross_sum'],-4)
        self.assertEqual(r['totals']['length_1']['n'],2)
        self.assertEqual(r['totals']['length_1']['brier'],0)

    def test_exact_contracts_do_not_share_training(self):
        rows=[Quote(i*MINUTE,100_000_000+i*20_000_000,110_000_000+i*20_000_000) for i in range(3)]
        r=analyze({'a':rows,'b':rows})
        self.assertEqual(r['totals']['all_pairs']['n'],4)
        self.assertNotIn('length_1',r['totals'])

    def test_missing_interval_is_not_an_outcome(self):
        r=analyze({'a':[Quote(0,100,110),Quote(2*MINUTE,120,130)]})
        self.assertEqual(r['sequence_gaps'],1)
        self.assertNotIn('all_pairs',r['totals'])

    def test_settlement_precedes_new_forecast_without_seeing_next_outcome(self):
        # At minute 2 the previous U-conditioned outcome is positive; the
        # forecast must remain 1.0 even though the next quote collapses.
        rows=[Quote(i*MINUTE,b,b+10_000_000) for i,b in enumerate(
              [100_000_000,120_000_000,140_000_000,80_000_000])]
        r=analyze({'a':rows})['totals']['length_1']
        self.assertEqual(r['n'],1)
        self.assertEqual(r['brier'],1)
        self.assertEqual(r['baseline_brier'],1)

    def test_duplicate_time_rejected(self):
        with self.assertRaises(ValueError):analyze({'a':[Quote(0,1,2),Quote(0,2,3)]})
