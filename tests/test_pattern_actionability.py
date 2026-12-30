from datetime import datetime, timedelta, timezone
import unittest
from midas_core.pattern_actionability import timing, summarize

T = datetime(2026, 12, 22, 15, tzinfo=timezone.utc)
S = timedelta(seconds=1)


def clocks(*seconds):
    return [(T+s*S,T+(s+1)*S) for s in seconds]


def run(rows, **changes):
    args = dict(recognized=T+S, cutoff=T+300*S, entry_delay=10*S,
                exit_delay=5*S, max_wait=20*S, max_gap=70*S, horizon=60*S)
    args.update(changes)
    return timing(rows, **args)


class TimingTests(unittest.TestCase):
    def test_first_later_pair(self):
        r = run(clocks(0, 10, 20, 65, 70, 80))
        self.assertEqual((r['status'], r['entry'], r['exit']), ('sampled_pair',2,4))

    def test_short_pattern_vs_long_outcome(self):
        self.assertEqual(run(clocks(0,20,70), entry_delay=30*S,horizon=20*S)['status'], 'entry_window_too_short')
        self.assertEqual(run(clocks(0,35,70), entry_delay=30*S)['status'], 'sampled_pair')

    def test_receipt_clock(self):
        r = run([(T,T+S),(T+20*S,T+35*S),(T+70*S,T+71*S)])
        self.assertEqual(r['status'], 'entry_no_timely_sample')

    def test_gap(self):
        self.assertEqual(run(clocks(0,20,70),max_gap=40*S)['status'], 'exit_coverage_gap')

    def test_first_causal_exit_match(self):
        r = run(clocks(0,20,40,60,80,100), horizon=None,
                exit_signals=[(T,T+30*S),(T+22*S,T+45*S),(T+50*S,T+85*S)])
        self.assertEqual((r['entry'],r['exit']), (1,3))

    def test_missing_exit_and_cutoff(self):
        self.assertEqual(run(clocks(0,20,70), horizon=None,exit_signals=[])['status'], 'exit_signal_unobserved')
        self.assertEqual(run(clocks(0,20,70), cutoff=T+65*S)['status'], 'exit_beyond_cutoff')

    def test_bad_order(self):
        with self.assertRaises(ValueError): run(clocks(0,20,10))

    def test_unknowns_not_zero(self):
        common = dict(pattern_id='p',instrument_type='stock',provenance='synthetic',quantity=1,cost_model={'version':'synthetic'},instrument='synthetic-stock',session_kind='regular',session=T.isoformat(),frozen_at=(T-timedelta(days=1)).isoformat(),timing_policy=('test',),feed='test')
        rows = [dict(common,occurrence_id='a',status='sampled_net_estimate',estimated_net='2'),
                dict(common,occurrence_id='b',status='exit_no_timely_sample',estimated_net=None)]
        r = summarize(rows)
        self.assertEqual(r['scored_positive_fraction'],1)
        self.assertEqual(r['all_occurrence_positive_bounds'],[.5,1])
        self.assertIsNone(r['complete_sample_mean_net'])
        with self.assertRaises(ValueError): summarize(rows+rows)
        with self.assertRaises(ValueError): summarize([rows[0],dict(rows[1],timing_policy=('different',))])


if __name__ == '__main__':
    unittest.main()
