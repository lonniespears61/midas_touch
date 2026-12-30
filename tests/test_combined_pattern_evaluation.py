"""Synthetic evidence only; no broker, raw data or order path."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import unittest

from midas_core.combined_pattern_evaluation import Context, Evidence, replay

T = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)
M = timedelta(minutes=1)
D = timedelta(days=1)
SCOPE = "synthetic|stock|feed|return|regular|v1"


def row(day, minute, a, b, outcome, *, known_late=False, avail=None,
        instrument="LISTING1", occurrence=None):
    ref = T + day*D + minute*M
    decision = ref
    target = ref + 5*M
    f = {"a@1": Context(str(a), decision)}
    if b is not None:
        f["b@1"] = Context(str(b), decision+M if known_late else decision)
    return Evidence(SCOPE, instrument, occurrence or f"{instrument}-{day}-{minute}",
                    ref, decision, target, f, str(outcome) if outcome is not None else None,
                    (avail or target) if outcome is not None else None)


def evaluate(rows, **kw):
    args = dict(scope=SCOPE, feature_ids=("a@1", "b@1"),
                frozen_at=T+D, evaluation_start=date(2026,12,3),
                as_of=T+10*D, horizon_minutes=5, min_observations=1, min_days=1)
    args.update(kw)
    return replay(rows, **args)


class CombinedTests(unittest.TestCase):
    def test_interaction_only_joint_has_skill(self):
        # Both marginals are 50/50; equality determines direction exactly.
        data = [row(d, i*10, a,b, 1 if a==b else -1)
                for d in (0,1,2,3) for i,(a,b) in enumerate([(0,0),(0,1),(1,0),(1,1)])]
        r = evaluate(data)
        self.assertEqual(r["counts"]["joint_scored"],8)
        for model in ("baseline","a@1","b@1"):
            p = r["matched_comparisons"][model]
            self.assertEqual((p["matched"],p["joint_brier"],p["comparator_brier"]), (8,0,.5))
            self.assertEqual(p["equal_day_delta"],-.5)
        self.assertFalse(r["profitability_evaluated"])

    def test_correlated_features_do_not_multiply_confidence(self):
        data = [row(d, i*10,1,1, y) for d in (0,1,2)
                for i,y in enumerate([1,1,1,-1])]
        r = evaluate(data)
        f = r["forecasts"][0]["estimates"]
        self.assertEqual(f["a@1|b@1"]["probabilities"]["up"],.75)
        self.assertEqual(f["a@1|b@1"]["probabilities"],f["a@1"]["probabilities"])
        self.assertEqual(r["matched_comparisons"]["a@1"]["joint_minus_comparator"],0)

    def test_conflicting_evidence_uses_observed_joint(self):
        data = [row(d,i*10,a,b,y) for d in (0,1,2)
                for i,(a,b,y) in enumerate([(1,0,-1),(1,1,1),(1,1,1),(0,1,-1)])]
        f = evaluate(data)["forecasts"][0]["estimates"]
        self.assertAlmostEqual(f["a@1"]["probabilities"]["up"],2/3)
        self.assertEqual(f["a@1|b@1"]["probabilities"]["down"],1)

    def test_updates_only_after_day_and_mature_clock(self):
        data = [row(0,0,1,1,1),row(1,0,1,1,1,avail=T+2*D+10*M),
                row(2,0,1,1,-1),row(2,20,1,1,-1),row(3,0,1,1,1)]
        f = evaluate(data)["forecasts"]
        p = [x["estimates"]["a@1|b@1"] for x in f]
        self.assertEqual([x["n"] for x in p],[1,1,4])
        self.assertEqual([x["probabilities"]["up"] for x in p],[1,1,.5])

    def test_unknown_or_late_feature_not_false(self):
        data = [row(0,0,1,0,1),row(1,0,1,None,-1),
                row(2,0,1,None,-1),row(2,10,1,0,-1,known_late=True),
                row(2,20,1,0,1)]
        r = evaluate(data)
        self.assertEqual(r["counts"]["unknown_context"],2)
        self.assertEqual(r["counts"]["joint_scored"],1)
        self.assertEqual(r["forecasts"][2]["estimates"]["a@1|b@1"]["n"],1)

    def test_unseen_joint_abstains_despite_individual_support(self):
        data = [row(0,0,1,0,1),row(1,0,0,1,1),row(2,0,1,1,1)]
        r = evaluate(data)
        f = r["forecasts"][0]
        self.assertIsNone(f["estimates"]["a@1|b@1"]["probabilities"])
        self.assertIsNotNone(f["estimates"]["a@1"]["probabilities"])
        self.assertEqual(r["matched_comparisons"]["baseline"]["matched"],0)

    def test_future_outcome_not_scored_and_session_support(self):
        data = [row(0,0,1,1,1),row(0,10,1,1,1),row(2,0,1,1,1,avail=T+8*D)]
        r = evaluate(data,as_of=T+3*D,min_days=2)
        self.assertEqual(r["counts"]["pending_outcomes"],1)
        self.assertEqual(r["counts"]["joint_supported"],0)
        self.assertEqual(r["forecasts"][0]["estimates"]["a@1|b@1"]["days"],1)

    def test_third_context_incremental_contribution(self):
        data = []
        for d in (0, 1, 2):
            for i, (a, b, c) in enumerate(
                    (a,b,c) for a in (0,1) for b in (0,1) for c in (0,1)):
                r = row(d,i*10,a,b,1 if (a+b+c)%2 else -1)
                data.append(replace(r, features={**r.features,
                    "news@1": Context(str(c),r.decision_at)}))
        result = evaluate(data,feature_ids=("a@1","b@1","news@1"))
        pair = result["matched_comparisons"]["a@1|b@1"]
        self.assertEqual((pair["matched"],pair["joint_brier"],pair["comparator_brier"]),(8,0,.5))
        delta = result["forecasts"][0]["joint_probability_delta"]["a@1|b@1"]
        self.assertEqual(delta,{"up":-.5,"down":.5,"unchanged":0})

    def test_duplicate_target_and_future_freeze_rejected(self):
        a = row(0,0,1,1,1)
        with self.assertRaises(ValueError):
            evaluate([a,row(0,0,1,1,-1,occurrence="duplicate-other-id")])
        with self.assertRaises(ValueError):
            evaluate([a],frozen_at=T+2*D)

    def test_flat_outcome_and_separate_instrument_support(self):
        data = [row(0,0,1,1,0),row(1,0,1,1,0,instrument="LISTING2"),
                row(2,0,1,1,0,instrument="LISTING3")]
        r = evaluate(data,min_days=2)
        f = r["forecasts"][0]["estimates"]["a@1|b@1"]
        self.assertEqual((f["instruments"],f["days"],f["probabilities"]["unchanged"]), (2,2,1))
        self.assertEqual(r["matched_comparisons"]["baseline"]["joint_brier"],0)
        self.assertFalse(r["independent_support_certified"])


if __name__ == "__main__":
    unittest.main()
