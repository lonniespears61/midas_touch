# Opportunity-first daily blind-spot audit

After each forward session, use the opportunity-first replay's best observed
windows, frozen predictions and actual paper results (if authorized), and the
separate retrospective diagnostic replay. Review every supported clue family
(including new patterns, volume, price shapes, timing and news), separately for
SPY 0DTE and low-float momentum. Record what was missed, why, and a concrete
proposed change. Do not revise the historical market-only replay or use
retrospectively discovered news as a real-time forecast.

This read-only first-pass utility consumes reviewed evidence and generates
retrospective searches, diagnoses repeated distinct misses, and tracks correction
and retesting. It does not itself perform web searches, verify event identities,
run a counterfactual model, produce forecasts, or apply modifications to Cronkite
or the prediction engine. Those steps remain the responsibility of the existing
learning workflow and review. Reuse PR #109's point-in-time coverage context;
successful polling alone cannot demonstrate exhaustive news coverage.

Run locally once the actual data is available, after a complete daily review:

```text
python -m research.news_blind_spot_audit --journal PRIVATE_CRONKITE.sqlite3 --manifest PRIVATE_DAY.json --output PRIVATE_DAY_REVIEW.json
python -m research.news_blind_spot_audit --journal PRIVATE_CRONKITE.sqlite3 --manifest PRIVATE_NEXT_DAY.json --previous PRIVATE_DAY_REVIEW.json --output PRIVATE_NEXT_REVIEW.json
```

The private checkpoints preserve earlier adjudicated observations and corrections
without rewriting prior outcomes; use a single worker and a new output path.
Retain complete reviewed input and daily results only within existing data
permissions and six-calendar-month retention. Reconcile unresolved case
corrections explicitly, never overwrite an archived forecast or double-count a
syndicated headline. No raw private market or journal data is published.

## Manifest

Optional arrays: `missed_moves`, `news_cases`, `observations`, `corrections`.
Each ordinary observation: strategy (`SPY_0DTE` or `LOW_FLOAT`), stable event_id
(one independent event), family (e.g. political leadership or volume breakout),
stage (collection, recognition, prediction, or diagnostic_recognition), start,
deadline, reviewed_at (offset-aware actual timestamps), outcome (pass, miss,
late, unknown), evidence_ref for any non-unknown judgement, version (actual
model/configuration version for retesting), optional candidate_changes.
An unresolved case is not a miss. The reviewer's evidence must establish the
actual outcome and the data available before the decision; use private retained
records, not assumed labels. Separate contemporaneous from hindsight diagnostics.

For a missed move give strategy, symbol, start/end of the window, aliases,
industry and optional event_terms; generated queries are retrospective search
suggestions, not causal labels. For a news case use the same common identity and
clocks plus verified external_source, keywords, source_candidates, independently
reviewed verified_observation_ids, optionally dismissed_observation_ids for
keyword leads reviewed and ruled out, coverage_ref and search_complete only if
the retained coverage and variant search were independently checked. Unknown
coverage or unreviewed leads prevent an absence diagnosis. Recognition requires
a contemporaneous recognition record: recognized Boolean, recorded_at,
evidence_ref, version. A separately performed frozen-model replay with a missed
article can be supplied as counterfactual with recognized Boolean, evidence_ref,
version. It stays a diagnostic even if collection and recognition both failed.
market_response_ref can point to the exact actual market evidence; headlines
and temporal correlation alone do not establish a causal price effect.

A correction contains strategy/family/stage, unique actual version, change,
applied_at and evidence_ref (actual deployment/configuration or rule-change
receipt, not a planned change). One miss suggests a correction; two independent
events flag a recurring blind spot. Only a subsequent independent known-outcome
case evaluated against that actual corrected version tests the fix. Unknown or
wrong-version events cannot close it, and any subsequent failure under the
correction calls for another review. No automatic parameter or source changes.

## Initial external coverage checks (not historical training data)

Known independently reported cases for reviewing search and coverage; verify
exact article publication times separately before a minute-level audit. Do not
assume these moved SPY or any low-float stock. Since they predate the forward
learning period or the retained journal window, treat missing journal data as
unknown, not evidence of a miss.

* 2025-10-30, Andrew's royal titles removed: Reuters report
  https://www.investing.com/news/world-news/king-charles-strips-brother-andrew-of-titles-and-his-home-4321414
* 2026-02-05, Norwegian former PM Thorbjorn Jagland investigation announced:
  https://www.reuters.com/world/norway-police-open-investigation-into-ex-prime-minister-jagland-over-epstein-2026-02-05/
* 2026-02-09, UK leadership crisis and market response (sterling/gilts; rate
  expectations also mattered):
  https://www.reuters.com/world/uk/sterling-slides-starmer-crisis-rate-cut-bets-2026-02-09/
* 2026-02-26, former Norwegian foreign minister Borge Brende steps down as WEF CEO:
  https://fixedincome.fidelity.com/ftgw/fi/FINewsArticle?id=202602260619RTRSNEWSCOMBINED_KBN3PG19X-OUSTP_1

Resolve the owner's Cuba-related and Nvidia-related examples against exact dated
reports before treating them as test cases. Add official presidential and
vice-presidential economic-policy statements, corporate announcements and
verified no-impact comparison events as the forward days accumulate. This
initial list is not a claim that any mentioned person committed wrongdoing.

## Executive review

What opportunity occurred? What did Midas predict and what happened? What clue
was missed? Was it unavailable, unrecognized, or incorrectly interpreted?
What changed, and did the next similar event confirm the change? Report net
hypothetical profit/loss separately from actual paper/real money. Routine
research gaps stay local; Newsboy sends only actionable or mandatory critical
alerts. No spending, deployment, orders or risk-policy changes.

Optional `replay_reviews` entries contain the existing PR #112 local day JSON
`path`, strategy and explicit `forward_start` date (first post-history session).
This automatically extracts top retained profitable hindsight windows and compares
overlap with original closed modeled predictions. Both unmatched and partially
captured windows are leads for review, not independently established misses.
The replay output retains at most 50 discovery windows per day; this adapter
explicitly reports that bounded coverage. It never modifies the day record,
claims a fill, or retroactively searches historical market-only days for news.
Forward unmatched windows create bounded retrospective query suggestions.
