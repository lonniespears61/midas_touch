import unittest
from research.fmp_historical import choose

def state(n, wins, mean, events=1):
    return dict(n=n, wins=wins, sum=n*mean, events=events,
                days=["a","b"], identities=["x","y"])

class ProbabilityRankingTests(unittest.TestCase):
    def test_frequency_over_count(self):
        model={"entry:a":state(1000,510,.01),"entry:b":state(100,90,.02)}
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:b")

    def test_negative_expectation_excluded(self):
        model={"entry:a":state(100,99,-.01),"entry:b":state(100,70,.01)}
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:b")

    def test_no_positive_expectation(self):
        self.assertIsNone(choose({"hold:a":state(100,90,0)},["a"],"hold"))

    def test_sparse_or_no_event_excluded(self):
        model={"entry:a":state(100,100,.01,0),"entry:b":state(100,80,.01)}
        model["entry:b"]["days"]=["a"]
        self.assertIsNone(choose(model,["a","b"],"entry"))


class TradeEvaluationTests(unittest.TestCase):
    def test_outcomes_and_unmatched_windows(self):
        from research.fmp_historical import evaluate_path
        records=[
            dict(status="closed",gross_return=.1,entry_at_ns=10,exit_at_ns=20),
            dict(status="closed",gross_return=-.05,entry_at_ns=30,exit_at_ns=40),
            dict(status="unresolved_exit",gross_return=None)]
        windows=[dict(entry_at_ns=12,exit_at_ns=18,gross_return=.2),
                 dict(entry_at_ns=50,exit_at_ns=60,gross_return=.3)]
        result=evaluate_path(records,windows)
        self.assertEqual(result["counts"],dict(gross_wins=1,gross_losses=1,net_unknown=2,unresolved=1))
        self.assertAlmostEqual(result["gross_return_sum"],.05)
        self.assertIsNone(result["net_return"])
        self.assertEqual(result["unmatched_hindsight_windows"],windows[1:])
        self.assertTrue(result["unresolved_overlap_possible"])

    def test_abstention_preserves_windows(self):
        from research.fmp_historical import evaluate_path
        windows=[dict(entry_at_ns=10,exit_at_ns=20,gross_return=.1)]
        self.assertEqual(evaluate_path([],windows)["unmatched_hindsight_windows"],windows)


class BenFeedbackTests(unittest.TestCase):
    def test_prior_day_feedback_changes_adaptive_not_frozen(self):
        from midas_core.ben_learning import fmp_replay_feedback
        import json
        model={"entry:a":state(100,90,.02),"entry:b":state(100,70,.01)}
        feedback={}
        for day in ("2026-08-12","2026-08-13"):
            feedback=fmp_replay_feedback(feedback,day=day,trades=[
                dict(source_identity="x",signal_at_ns=1,pattern="entry:a",
                     status="closed",gross_return=-.1,net_return=None)],
                evaluations=[])
        restored=json.loads(json.dumps(feedback))
        self.assertEqual(choose(model,["a","b"],"entry",restored)[2],"entry:b")
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:a")
        with self.assertRaises(ValueError):
            fmp_replay_feedback(restored,day="2026-08-13",trades=[],evaluations=[])

    def test_unresolved_not_counted_as_loss(self):
        from midas_core.ben_learning import fmp_replay_feedback
        result=fmp_replay_feedback({},day="2026-08-12",trades=[
            dict(source_identity="x",signal_at_ns=1,pattern="entry:a",
                 status="unresolved_exit",gross_return=None,net_return=None)],
            evaluations=[dict(unmatched_hindsight_windows=[{}])])
        self.assertEqual(result["patterns"]["entry:a"]["n"],0)
        self.assertEqual(result["unmatched_windows"],1)


class BenAbstentionTests(unittest.TestCase):
    def test_signed_abstention_feedback_changes_only_adaptive(self):
        from midas_core.ben_learning import fmp_replay_feedback
        from research.fmp_historical import feedback_basis
        model={"entry:a":state(100,90,.02),"entry:b":state(100,70,.01)}
        feedback={}
        for day in ("2026-08-12","2026-08-13"):
            feedback=fmp_replay_feedback(feedback,day=day,trades=[],evaluations=[],
                abstentions={"entry:a":dict(n=10,wins=2,sum=-.2,identities=["x","y"]),
                             "entry:b":dict(n=10,wins=8,sum=.2,identities=["x","y"])})
        self.assertEqual(choose(model,["a","b"],"entry",feedback)[2],"entry:b")
        self.assertEqual(choose(model,["a","b"],"entry")[2],"entry:a")
        self.assertEqual(feedback_basis(feedback,"entry:b")[0],"abstained_path_wave")
        self.assertEqual(feedback["abstentions"]["entry:a"]["wins"],4)
        self.assertEqual(feedback["abstentions"]["entry:a"]["n"],20)

    def test_episode_evidence_takes_precedence(self):
        from research.fmp_historical import feedback_basis
        row=dict(n=10,wins=8,sum=.1,days=["a","b"],identities=["x","y"])
        feedback=dict(patterns={"entry:a":row},abstentions={"entry:a":row})
        self.assertEqual(feedback_basis(feedback,"entry:a")[0],"simulated_episode_gross")


class BenTimingTests(unittest.TestCase):
    def test_signed_timing_feedback_changes_hold_choice(self):
        from midas_core.ben_learning import fmp_replay_feedback
        model={"hold:a":state(100,90,.02),"hold:b":state(100,70,.01)}
        feedback={}
        for day in ("2026-08-12","2026-08-13"):
            feedback=fmp_replay_feedback(feedback,day=day,trades=[],evaluations=[],
                timing={"hold_timing":{"hold:a":dict(n=10,wins=2,sum=-.2,identities=["x","y"]),
                                      "hold:b":dict(n=10,wins=8,sum=.2,identities=["x","y"])}})
        self.assertEqual(choose(model,["a","b"],"hold",feedback)[2],"hold:b")
        self.assertEqual(choose(model,["a","b"],"hold")[2],"hold:a")

    def test_wait_timing_feedback_and_unknown_gap(self):
        from research.fmp_historical import timing_feedback, MINUTE, bounds
        from datetime import date
        co,cc=bounds(date(2026,8,12))
        seq=[(co+i*MINUTE,p,p,p,p,100) for i,p in enumerate((100,110,120,110,100))]
        cohorts={"entry_timing":{},"hold_timing":{}}
        decisions=[dict(at_ns=co+MINUTE,action="wait",keys=["entry:a"]),
                   dict(at_ns=co+2*MINUTE,action="hold",keys=["hold:b"]),
                   dict(at_ns=co+3*MINUTE,action="sell",keys=["hold:b"]),
                   dict(at_ns=co+9*MINUTE,action="sell",keys=["hold:c"])]
        counts=timing_feedback(seq,co,cc,decisions,"2026-08-12","x",cohorts)
        self.assertEqual(counts,dict(wait_positive=1,hold_negative=1,sell_negative=1,unknown_sell=1))
        self.assertGreater(cohorts["entry_timing"]["entry:a"]["sum"],0)
        self.assertLess(cohorts["hold_timing"]["hold:b"]["sum"],0)
        self.assertNotIn("hold:c",cohorts["hold_timing"])
