"""Retrospective, read-only learning audit for both intraday strategies.

Inputs are adjudicated evidence, not automatic truth inferred from headlines.
A later independent event must test the applied correction's actual version.
No execution path, forecast rewrite, or source configuration mutation.
"""
from collections import defaultdict
from datetime import datetime, timezone
import json
import re

STRATEGIES = {"SPY_0DTE", "LOW_FLOAT"}
STAGES = {"collection", "recognition", "prediction", "diagnostic_recognition"}
OUTCOMES = {"pass", "miss", "late", "unknown"}


def clock(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Timezone-aware evidence required")
    return stamp.astimezone(timezone.utc)


def nonempty(row, key):
    v = row.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("Missing " + key)
    return v.strip()


def strings(row, key):
    items = row.get(key, [])
    if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
        raise ValueError("Invalid " + key)
    return list(dict.fromkeys(x.strip() for x in items))


def scope(row):
    strategy = nonempty(row, "strategy")
    stage = nonempty(row, "stage")
    if strategy not in STRATEGIES or stage not in STAGES:
        raise ValueError("Unknown strategy or failure stage")
    return strategy, nonempty(row, "family"), stage


def review(observations, corrections):
    """Summarize durable reviewed cases; do not conflate independent stages.

    Each case is entered once per strategy/family/stage. Distinct syndicated
    reports of the same event use a single event_id. An unresolved case stays
    unknown; a diagnostic is never considered a live recognition pass.
    """
    groups, fixes, seen = defaultdict(list), defaultdict(list), set()
    for row in observations:
        key = scope(row)
        event = nonempty(row, "event_id")
        if (*key, event) in seen:
            raise ValueError("Duplicate event in same blind-spot scope")
        seen.add((*key, event))
        start, end, reviewed = (clock(row[k]) for k in ("start", "deadline", "reviewed_at"))
        if not start < end <= reviewed or row["outcome"] not in OUTCOMES:
            raise ValueError("Invalid completed review")
        if row["outcome"] != "unknown":
            nonempty(row, "evidence_ref")
        if row.get("version") is not None:
            nonempty(row, "version")
        strings(row, "candidate_changes")
        groups[key].append(row)
    for fix in corrections:
        key = scope(fix)
        for field in ("version", "change", "evidence_ref"):
            nonempty(fix, field)
        clock(fix["applied_at"])
        if any(old["version"] == fix["version"] for old in fixes[key]):
            raise ValueError("Correction version must be unique")
        fixes[key].append(fix)
    report = []
    for key, rows in sorted(groups.items()):
        rows.sort(key=lambda r: (clock(r["start"]), r["event_id"]))
        missed = [r for r in rows if r["outcome"] in {"miss", "late"}]
        if not missed:
            continue
        known_fixes = [f for f in fixes[key] if any(
            clock(r["reviewed_at"]) < clock(f["applied_at"]) for r in missed)]
        fix = max(known_fixes, key=lambda f: clock(f["applied_at"]), default=None)
        status = "repeated_blind_spot" if len(missed) > 1 else "first_miss"
        tests, later_unverified = [], []
        if fix:
            later = [r for r in rows if clock(r["start"]) > clock(fix["applied_at"])]
            tests = [r for r in later if r.get("version") == fix["version"] and r["outcome"] != "unknown"]
            later_unverified = [r["event_id"] for r in later if r not in tests]
            # A failure requires a new correction, even after another pass.
            status = ("correction_failed_again" if any(r["outcome"] in {"miss", "late"} for r in tests)
                      else "correction_passed_observed_tests" if tests else "awaiting_next_event")
            if status == "correction_passed_observed_tests" and later_unverified:
                status = "correction_passed_but_later_cases_unresolved"
        report.append(dict(strategy=key[0], family=key[1], stage=key[2], status=status,
                           distinct_misses=len(missed), missed_events=[r["event_id"] for r in missed],
                           proposed_changes=sorted({c for r in missed for c in strings(r, "candidate_changes")}),
                           applied_correction=fix,
                           later_tests=[{"event_id": r["event_id"], "outcome": r["outcome"]} for r in tests],
                           later_unverified=later_unverified))
    return report


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.casefold()))


def search_plan(move):
    strategy = nonempty(move, "strategy")
    if strategy not in STRATEGIES:
        raise ValueError("Unknown strategy")
    start, end = clock(move["start"]), clock(move["end"])
    if start >= end:
        raise ValueError("Invalid market movement window")
    names = list(dict.fromkeys([nonempty(move,"symbol"), *strings(move,"aliases"), *strings(move,"industry")]))
    clues = strings(move,"event_terms") or (
        ["Federal Reserve", "president", "vice president", "tariffs", "geopolitics", "leadership scandal"]
        if strategy == "SPY_0DTE" else
        ["company announcement", "financing", "FDA", "earnings", "executive change", "SEC filing"])
    return dict(strategy=strategy, start=start.isoformat(), end=end.isoformat(),
                queries=[f'"{n}" {c}' for n in names for c in clues])


def news_case(db, case):
    """Review existing Cronkite source receipts against a separately verified event.

    Exact reviewed IDs establish matches, keyword candidates merely aid review.
    A completed search with explicit coverage evidence is needed to diagnose
    a missing or late article. No journal receipt is invented by the audit.
    """
    external = nonempty(case, "external_source")
    reviewed = clock(case["reviewed_at"])
    start, deadline = clock(case["start"]), clock(case["deadline"])
    if not start < deadline <= reviewed:
        raise ValueError("Invalid news review window")
    ids = case.get("verified_observation_ids", [])
    if not isinstance(ids, list) or len(set(ids)) != len(ids) or any(type(i) is not int or i < 1 for i in ids):
        raise ValueError("Expected distinct reviewed observation IDs")
    keywords = strings(case, "keywords")
    lead_terms = [words(k) for k in keywords if words(k)]
    leads, matches = [], []
    for oid, src, seen, payload in db.execute(
            "SELECT id,source,observed_at,payload FROM observations ORDER BY id"):
        received = clock(seen)
        if not start <= received <= reviewed or src == "manual":
            continue
        item = json.loads(payload)
        w = words(str(item.get("title") or "") + " " + str(item.get("excerpt") or ""))
        if lead_terms and any(t <= w for t in lead_terms):
            leads.append(oid)
        if oid in ids:
            matches.append((oid, received))
    if set(ids) != {m[0] for m in matches}:
        raise ValueError("Reviewed match absent, manual or outside event window")
    timely = [r for r in matches if r[1] <= deadline]
    unreviewed = sorted(set(leads) - set(ids) - set(case.get("dismissed_observation_ids", [])))
    complete = bool(case.get("coverage_ref")) and case.get("search_complete") is True and not unreviewed
    collection = "pass" if timely else ("late" if matches else "miss") if complete else "unknown"
    proposed = [f"Review search term: {k}" for k in keywords] + [
        f"Review source: {s}" for s in strings(case,"source_candidates")]
    base = {k:case[k] for k in ("strategy","family","event_id","start","deadline","reviewed_at")}
    # Collection and recognition versions are independent, never assumed equal.
    observations = [dict(base, stage="collection", outcome=collection,
                         evidence_ref=external + " | " + str(case.get("coverage_ref") or "receipt"),
                         version=case.get("collection_version"), candidate_changes=proposed)]
    recognition = case.get("recognition")
    outcome = "unknown"
    ref = None
    version = None
    if recognition is not None:
        if not isinstance(recognition, dict) or type(recognition.get("recognized")) is not bool:
            raise ValueError("Explicit recognition evidence required")
        when = clock(recognition["recorded_at"])
        if not timely or not min(r[1] for r in timely) <= when <= deadline:
            raise ValueError("Recognition evidence must be contemporaneous with captured event")
        ref, version = nonempty(recognition,"evidence_ref"), recognition.get("version")
        outcome = "pass" if recognition["recognized"] else "miss"
    observations.append(dict(base, stage="recognition", outcome=outcome, evidence_ref=ref,
                             version=version, candidate_changes=proposed))
    diagnostic = case.get("counterfactual")
    if diagnostic is not None:
        if type(diagnostic.get("recognized")) is not bool:
            raise ValueError("Explicit frozen-model replay result required")
        reference = nonempty(diagnostic, "evidence_ref")
        version = nonempty(diagnostic,"version")
        observations.append(dict(base, stage="diagnostic_recognition",
                                 outcome="pass" if diagnostic["recognized"] else "miss",
                                 evidence_ref=reference, version=version, candidate_changes=proposed))
    return dict(event_id=base["event_id"], strategy=base["strategy"], external_source=external,
                first_receipt=min((m[1] for m in matches),default=deadline).isoformat() if matches else None,
                unreviewed_leads=unreviewed, verified_observation_ids=ids,
                market_response_ref=case.get("market_response_ref"), observations=observations)


def replay_leads(record, strategy, forward_start):
    """Identify unmatched hindsight windows in an existing PR #112 day record.

    Candidate windows, not independently proved misses or executable profits.
    Preserve actual original predictions and distinguish shadow outcomes.
    Only forward sessions get news search candidates.
    """
    from datetime import date, timedelta
    if strategy not in STRATEGIES:
        raise ValueError("Unknown strategy")
    day = date.fromisoformat(record["date"])
    boundary = date.fromisoformat(forward_start)
    if record.get("status") not in {"replayed", "no_eligible_paths"} or record.get("actual_fills") is not False:
        raise ValueError("Expected historical opportunity-first replay record")
    predictions = record.get("predictions", [])
    windows=[]
    searches=[]
    for w in record.get("discovery_windows", []):
        symbol=nonempty(w,"instrument")
        buy,sell=clock(w["buy_at"]),clock(w["sell_at"])
        if buy>=sell or type(w["net_nano"]) is not int or w["net_nano"]<=0:
            raise ValueError("Invalid observed opportunity window")
        overlaps=[p for p in predictions if p.get("instrument")==symbol and
                  p.get("status")=="closed" and clock(p["entry_at"])<sell and clock(p["exit_at"])>buy]
        # Overlap indicates some predicted participation, not capture of the
        # optimum. No label implies a real buy or an attainable perfect fill.
        windows.append(dict(instrument=symbol,buy_at=w["buy_at"],sell_at=w["sell_at"],
                            hindsight_net_nano=w["net_nano"],
                            prediction_overlap=len(overlaps),
                            review="review_partial_or_full_capture" if overlaps else "review_unmatched_window",
                            precursor_examples=w.get("precursor_examples",[])))
        if not overlaps and day>=boundary:
            searches.append(search_plan(dict(strategy=strategy,symbol="SPY" if strategy=="SPY_0DTE" else symbol,
                                             start=(buy-timedelta(hours=4)).isoformat(),end=sell.isoformat())))
    return dict(date=record["date"],strategy=strategy,windows=windows,
                total_discovery_windows=record.get("discovery_window_count",len(windows)),
                reviewed_windows=len(windows),retrospective_searches=searches,
                actual_paper_profit_or_loss=None)
