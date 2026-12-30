"""Offline reliability of frozen, matched pattern predictions, not a trading rule."""
from dataclasses import dataclass
from datetime import date, datetime
from math import isclose, isfinite
from statistics import mean

from midas_core.probability_learning import outcome_contribution
from midas_core.pythagoras import utc
from midas_core.session_calendar import ET, session_hours

MAX_DAYS = 120
MAX_ROWS = 20000
KINDS = ("movement_bp", "modeled_net_usd", "realized_net_usd")


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 1024


def _probabilities(value):
    if value is None:
        return None
    if (not isinstance(value, tuple) or len(value) != 3
            or any(type(v) not in (int, float) or not isfinite(v) or not 0 <= v <= 1
                   for v in value)
            or not isclose(sum(value), 1, rel_tol=0, abs_tol=1e-9)):
        raise ValueError("Expected frozen positive/negative/flat probability tuple")
    return value


@dataclass(frozen=True)
class Profile:
    scope: str  # verified cohort, feed, price basis, session and exact target definition
    pattern_version: str
    comparator_version: str
    outcome_kind: str
    scenario_version: str  # horizon or complete exit/quantity/cost scenario

    def __post_init__(self):
        if (not all(_name(v) for v in (self.scope, self.pattern_version,
                                      self.comparator_version, self.scenario_version))
                or self.pattern_version == self.comparator_version
                or self.outcome_kind not in KINDS):
            raise ValueError("Explicit distinct frozen comparable profiles required")


@dataclass(frozen=True)
class Pair:
    """One recognized occurrence and its original same-target forecast pair.

    The authorized source adapter verifies the frozen forecast lineage, market
    identity, target and eligibility. Missing forecasts/outcomes remain unknown.
    This object is not itself proof of source authenticity or fillability.
    """
    profile: Profile
    occurrence_id: str
    instrument: str
    target_id: str
    recognized_at: datetime
    decision_at: datetime
    target_at: datetime
    pattern_probabilities: tuple | None
    comparator_probabilities: tuple | None
    outcome: str | None = None
    available_at: datetime | None = None


@dataclass(frozen=True)
class Day:
    """One verified calendar session's planned opportunities.

    eligible is the frozen count of candidate anchors, including unknown states.
    unknown is the number with unknown recognition state. All remaining anchors
    not represented in pairs are verified nonmatches, not missing outcomes.
    A missing day record is unknown; an unverified day is not scored.
    """
    profile: Profile
    session: date
    evidence_id: str
    eligible: int
    unknown: int
    pairs: tuple
    coverage_verified: bool
    coverage_available_at: datetime | None = None


def _brier(p, sign):
    return sum((v-int(i == sign))**2 for i,v in enumerate(p))


def _window(days, records, as_of, minimum_days, minimum_coverage):
    totals = dict(planned_days=len(days), missing_days=0, verified_days=0,
                  unverified_days=0, eligible=0, unknown_recognition=0,
                  recognized=0, pending=0, abstained=0, matched=0)
    daily = []
    positive_probabilities = []
    positive_outcomes = []
    instruments = set()
    for day in days:
        row = records.get(day)
        if row is None:
            totals["missing_days"] += 1
            continue
        if (not row.coverage_verified or row.coverage_available_at is None
                or utc(row.coverage_available_at)>as_of):
            totals["unverified_days"] += 1
            continue
        totals["verified_days"] += 1
        totals["eligible"] += row.eligible
        totals["unknown_recognition"] += row.unknown
        totals["recognized"] += len(row.pairs)
        scores = []
        for p in row.pairs:
            if p.available_at is None or utc(p.available_at) > as_of:
                totals["pending"] += 1
                continue
            if p.pattern_probabilities is None or p.comparator_probabilities is None:
                totals["abstained"] += 1
                continue
            sign, _ = outcome_contribution(p.outcome)
            a = _brier(p.pattern_probabilities, sign)
            b = _brier(p.comparator_probabilities, sign)
            scores.append((a,b))
            totals["matched"] += 1
            positive_probabilities.append(p.pattern_probabilities[0])
            positive_outcomes.append(int(sign == 0))
            instruments.add(p.instrument)
        daily.append(dict(day=day.isoformat(), evidence_id=row.evidence_id,
                          eligible=row.eligible, unknown_recognition=row.unknown,
                          recognized=len(row.pairs), matched=len(scores),
                          pattern_brier=mean(a for a,b in scores) if scores else None,
                          comparator_brier=mean(b for a,b in scores) if scores else None,
                          improvement=mean(b-a for a,b in scores) if scores else None))
    scored = [d for d in daily if d["matched"]]
    known = totals["eligible"]-totals["unknown_recognition"]
    day_coverage = totals["verified_days"]/len(days)
    recognition_coverage = known/totals["eligible"] if totals["eligible"] else None
    outcome_coverage = totals["matched"]/totals["recognized"] if totals["recognized"] else None
    recurrence = totals["recognized"]/known if known else None
    complete_recognition = (totals["verified_days"] == len(days)
                            and totals["unknown_recognition"] == 0
                            and totals["eligible"] > 0)
    reliable_comparison = (len(scored) >= minimum_days
                           and day_coverage >= minimum_coverage
                           and recognition_coverage is not None
                           and recognition_coverage >= minimum_coverage
                           and outcome_coverage is not None
                           and outcome_coverage >= minimum_coverage)
    return dict(**totals, day_coverage=day_coverage, recognition_coverage=recognition_coverage,
                outcome_coverage=outcome_coverage, observed_recurrence=recurrence,
                complete_recognition=complete_recognition, matched_days=len(scored),
                distinct_matched_instruments=len(instruments),
                pattern_day_equal_brier=mean(d["pattern_brier"] for d in scored) if scored else None,
                comparator_day_equal_brier=mean(d["comparator_brier"] for d in scored) if scored else None,
                day_equal_improvement=mean(d["improvement"] for d in scored) if scored else None,
                mean_positive_probability=mean(positive_probabilities) if positive_probabilities else None,
                observed_positive_frequency=mean(positive_outcomes) if positive_outcomes else None,
                comparison_coverage_met=reliable_comparison, daily=daily)


def review(records, *, profile, earlier_days, recent_days, frozen_at, as_of,
           minimum_days, minimum_coverage, minimum_skill_change):
    """Compare disjoint predeclared windows, no retrospective model selection.

    Positive skill is lower Brier loss than the matched comparator. Descriptive
    change uses equal session weights. No independence, significance, probability
    recalibration, permanent retirement, or automatic rule promotion is inferred.
    """
    earlier, recent = tuple(earlier_days), tuple(recent_days)
    days = earlier+recent
    freeze, now = utc(frozen_at), utc(as_of)
    if (not isinstance(profile, Profile) or not earlier or not recent
            or len(days)>MAX_DAYS or any(type(d) is not date for d in days)
            or any(a>=b for a,b in zip(days,days[1:]))
            or freeze.astimezone(ET).date()>=days[0] or freeze>now
            or type(minimum_days) is not int or minimum_days<2
            or minimum_days>min(len(earlier),len(recent))
            or type(minimum_coverage) not in (int,float)
            or not isfinite(minimum_coverage) or not 0<minimum_coverage<=1
            or type(minimum_skill_change) not in (int,float)
            or not isfinite(minimum_skill_change) or not 0<minimum_skill_change<=2):
        raise ValueError("Explicit frozen disjoint evaluation windows and thresholds required")
    for d in days:
        bounds = session_hours(d)
        if not bounds or d>=now.astimezone(ET).date():
            raise ValueError("Review completed exchange dates only")
    if not isinstance(records,(list,tuple)) or len(records)>MAX_DAYS:
        raise ValueError("Bounded day records required")
    by_day, occurrences, targets = {}, set(), set()
    count = 0
    for row in records:
        if (not isinstance(row,Day) or row.profile!=profile or row.session not in days
                or row.session in by_day or not _name(row.evidence_id)
                or type(row.eligible) is not int or type(row.unknown) is not int
                or not isinstance(row.pairs,tuple) or type(row.coverage_verified) is not bool
                or row.eligible<0 or row.unknown<0
                or row.unknown+len(row.pairs)>row.eligible):
            raise ValueError("Missing or inconsistent day evidence")
        if row.coverage_available_at is not None:
            stamp=utc(row.coverage_available_at)
            if stamp<utc(session_hours(row.session)[1]):
                raise ValueError("Day coverage cannot be certified before regular close")
        count += len(row.pairs)
        if count>MAX_ROWS:
            raise ValueError("Bounded occurrence evidence required")
        for p in row.pairs:
            if (not isinstance(p,Pair) or p.profile!=profile
                    or not all(_name(v) for v in (p.occurrence_id,p.instrument,p.target_id))):
                raise ValueError("Incompatible paired evidence")
            recognize,decision,target = map(utc,(p.recognized_at,p.decision_at,p.target_at))
            if (not recognize<=decision<target<=now
                    or recognize.astimezone(ET).date()!=row.session
                    or decision.astimezone(ET).date()!=row.session
                    or target.astimezone(ET).date()!=row.session
                    or p.occurrence_id in occurrences
                    or (p.instrument,p.target_id) in targets
                    or (p.instrument,target) in targets):
                raise ValueError("Duplicate occurrence/target or incompatible same-day clocks")
            occurrences.add(p.occurrence_id)
            targets.add((p.instrument,p.target_id))
            targets.add((p.instrument,target))
            _probabilities(p.pattern_probabilities)
            _probabilities(p.comparator_probabilities)
            if (p.outcome is None)!=(p.available_at is None):
                raise ValueError("Outcome and availability must be paired")
            if p.available_at is not None:
                if utc(p.available_at)<target:
                    raise ValueError("Outcome predates target")
                outcome_contribution(p.outcome)
        by_day[row.session]=row
    old = _window(earlier,by_day,now,minimum_days,minimum_coverage)
    new = _window(recent,by_day,now,minimum_days,minimum_coverage)
    change = None
    trend = "insufficient_comparable_evidence"
    if old["comparison_coverage_met"] and new["comparison_coverage_met"]:
        a,b = old["day_equal_improvement"],new["day_equal_improvement"]
        change = b-a
        if a>0 and b<=0:
            trend="observed_advantage_lost"
        elif change>=minimum_skill_change:
            trend="observed_strengthening"
        elif change<=-minimum_skill_change:
            trend="observed_weakening"
        else:
            trend="no_material_observed_change"
    recurrence = "insufficient_coverage"
    if old["complete_recognition"] and new["complete_recognition"]:
        recurrence = ("not_observed_recently" if old["recognized"] and not new["recognized"]
                      else "observed_in_both" if old["recognized"] and new["recognized"]
                      else "not_observed_earlier" if new["recognized"] else "not_observed")
    return dict(profile=dict(scope=profile.scope,pattern_version=profile.pattern_version,
                             comparator_version=profile.comparator_version,
                             outcome_kind=profile.outcome_kind,
                             scenario_version=profile.scenario_version),
                frozen_at=freeze.isoformat(), as_of=now.isoformat(),
                earlier=old,recent=new,skill_change=change,trend=trend,
                recurrence_status=recurrence,descriptive_only=True,
                independent_support_certified=False,retirement_authorized=False,
                probability_adjusted=False,order_authorized=False)
