from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import unittest

from midas_core.pattern_reliability import Day, Pair, Profile, review

DAYS = tuple(date(2026,12,d) for d in (1,2,3,4,7,8))
P = Profile("verified-fixture|SPY-option|feed|basis|regular",
            "pattern@1","baseline@1","movement_bp","15m@1")
BASE = (.5,.5,0.)
UP = (1.,0.,0.)
DOWN = (0.,1.,0.)
M = timedelta(minutes=1)


def at(d):
    return datetime(d.year,d.month,d.day,15,tzinfo=timezone.utc)


def pair(day, p=UP, b=BASE, y="1", i=0, **kw):
    ref=at(day)+i*20*M
    data=dict(profile=P,occurrence_id=f"{day}-{i}",instrument="fixture-contract",
              target_id=f"{day}-{i}",recognized_at=ref,decision_at=ref+M,
              target_at=ref+15*M,pattern_probabilities=p,comparator_probabilities=b,
              outcome=y,available_at=ref+15*M if y is not None else None)
    return Pair(**(data|kw))


def day(d,p=UP,b=BASE,y="1",**kw):
    data=dict(profile=P,session=d,evidence_id=str(d),eligible=1,unknown=0,
              pairs=(pair(d,p,b,y),),coverage_verified=True,
              coverage_available_at=at(d)+timedelta(hours=7))
    return Day(**(data|kw))


def assess(rows,**kw):
    args=dict(profile=P,earlier_days=DAYS[:3],recent_days=DAYS[3:],
              frozen_at=at(date(2026,11,30)),as_of=at(date(2026,12,9)),
              minimum_days=2,minimum_coverage=1.,minimum_skill_change=.1)
    return review(rows,**(args|kw))


class PatternReliabilityTests(unittest.TestCase):
    def test_detect_lost_advantage(self):
        data=[day(d,y="1" if i<3 else "-1") for i,d in enumerate(DAYS)]
        r=assess(data)
        self.assertEqual(r["trend"],"observed_advantage_lost")
        self.assertEqual(r["earlier"]["day_equal_improvement"],.5)
        self.assertEqual(r["recent"]["day_equal_improvement"],-1.5)
        self.assertEqual(r["skill_change"],-2)
        self.assertFalse(r["retirement_authorized"])

    def test_strengthening_and_weakening(self):
        rows=[day(d,p=BASE if i<3 else UP) for i,d in enumerate(DAYS)]
        self.assertEqual(assess(rows)["trend"],"observed_strengthening")
        rows=[day(d,p=UP if i<3 else (.8,.2,0.)) for i,d in enumerate(DAYS)]
        self.assertEqual(assess(rows,minimum_skill_change=.05)["trend"],"observed_weakening")

    def test_stable_and_calibration(self):
        rows=[day(d,p=(.75,.25,0.)) for d in DAYS]
        r=assess(rows)
        self.assertEqual(r["trend"],"no_material_observed_change")
        self.assertEqual(r["recent"]["mean_positive_probability"],.75)
        self.assertEqual(r["recent"]["observed_positive_frequency"],1)

    def test_zero_recognition_only_with_complete_coverage(self):
        rows=[day(d) if i<3 else day(d,pairs=()) for i,d in enumerate(DAYS)]
        r=assess(rows)
        self.assertEqual(r["recurrence_status"],"not_observed_recently")
        self.assertEqual(r["recent"]["observed_recurrence"],0)
        self.assertEqual(r["trend"],"insufficient_comparable_evidence")
        self.assertEqual(assess(rows[:-1])["recurrence_status"],"insufficient_coverage")
        rows[-1]=replace(rows[-1],unknown=1)
        self.assertEqual(assess(rows)["recurrence_status"],"insufficient_coverage")

    def test_unverified_days_pending_and_abstained(self):
        rows=[day(d) for d in DAYS]
        rows[3]=replace(rows[3],coverage_verified=False)
        rows[4]=day(DAYS[4],y=None)
        rows[5]=day(DAYS[5],p=None)
        r=assess(rows)
        self.assertEqual(r["trend"],"insufficient_comparable_evidence")
        self.assertEqual(r["recent"]["unverified_days"],1)
        self.assertEqual(r["recent"]["pending"],1)
        self.assertEqual(r["recent"]["abstained"],1)
        self.assertEqual(r["recent"]["matched"],0)

    def test_future_arrival_excluded(self):
        rows=[day(d) for d in DAYS]
        rows[-1]=replace(rows[-1],pairs=(replace(rows[-1].pairs[0],
                            available_at=at(date(2026,12,10))),))
        r=assess(rows)
        self.assertEqual(r["recent"]["pending"],1)
        self.assertIsNone(r["skill_change"])

    def test_future_day_coverage_is_not_known_absence(self):
        rows=[day(d) if i<3 else day(d,pairs=()) for i,d in enumerate(DAYS)]
        rows[-1]=replace(rows[-1],coverage_available_at=at(date(2026,12,10)))
        r=assess(rows)
        self.assertEqual(r["recurrence_status"],"insufficient_coverage")
        self.assertEqual(r["recent"]["unverified_days"],1)
        with self.assertRaises(ValueError):
            assess([replace(rows[0],coverage_available_at=at(DAYS[0]))]+rows[1:])

    def test_equal_day_not_overlapping_sample_weight(self):
        rows=[day(d) for d in DAYS]
        d=DAYS[3]
        many=tuple(pair(d,i=i,y="1") for i in range(8))
        rows[3]=day(d,eligible=8,pairs=many)
        rows[4]=day(DAYS[4],y="-1")
        r=assess(rows)
        self.assertEqual(r["recent"]["matched"],10)
        self.assertAlmostEqual(r["recent"]["day_equal_improvement"],(-1.5+.5+.5)/3)
        self.assertFalse(r["independent_support_certified"])

    def test_reject_conflicting_identity_and_invalid_clocks(self):
        rows=[day(d) for d in DAYS]
        with self.assertRaises(ValueError):
            assess(rows+[rows[0]])
        with self.assertRaises(ValueError):
            assess([replace(rows[0],pairs=(rows[0].pairs[0],rows[0].pairs[0]),eligible=2)]+rows[1:])
        bad=replace(rows[0].pairs[0],available_at=at(DAYS[0]))
        with self.assertRaises(ValueError):
            assess([replace(rows[0],pairs=(bad,))]+rows[1:])
        with self.assertRaises(ValueError):
            assess(rows,frozen_at=at(DAYS[0]))

    def test_separate_net_result_scope_and_valid_probability(self):
        rows=[day(d,y="0") for d in DAYS]
        net=replace(P,outcome_kind="modeled_net_usd",scenario_version="costs@1")
        netrows=[replace(r,profile=net,pairs=tuple(replace(p,profile=net,
                        pattern_probabilities=(0.,0.,1.)) for p in r.pairs)) for r in rows]
        r=assess(netrows,profile=net)
        self.assertEqual(r["recent"]["pattern_day_equal_brier"],0)
        with self.assertRaises(ValueError):
            assess(netrows)
        bad=replace(rows[0].pairs[0],pattern_probabilities=(.8,.8,0.))
        with self.assertRaises(ValueError):
            assess([replace(rows[0],pairs=(bad,))]+rows[1:])


if __name__=="__main__":
    unittest.main()
