# Pi / Ben offline incremental probability replay

This increment connects Pi's existing endpoint-return math and the integrated
RollingTally kernel to Ben's separate historical probability-review entry point.
It does not activate trading, replace Carnac's recommendations, or change
Ben's existing paper-performance report.

Run from the repository root:

```text
python agents/12-ben/ben.py --probability-input verified-development.json --output private-replay-output
```

Input JSON contains provenance (historical_development or synthetic), market
(instrument, feed, price_basis, session_kind), horizon_minutes (1/3/5/15/30/60),
candidates (lookback and window_sessions), and sessions. Each session contains
ordinal (verified exchange-session index), start/end (offset-aware ISO minute
boundaries), and ordered closes, each with end, available and price. This
offline increment requires historical availability approximated as bar
completion. The caller must verify identity, actual session calendar,
corporate-action/price basis, data provenance, licensing, and approved
development partition before supplying data. It is not a live/late-data
adapter. Lookback zero is the pooled baseline; other candidates condition
on observed close-to-close U/D/F sequences. Bounds: 0–60 movements,
1–90 sessions and at most 64 distinct candidates per run. These are
implementation limits for experimentation, not selected production rules.

Pi freezes each forecast from the contiguous prefix only. Ben evaluates
the original forecast when the exact target becomes available, then adds
the outcome once to that method's rolling statistics. Missing minute and
session boundaries invalidate unresolved forecasts; no cross-session
substitution. The report includes per-method coverage, abstentions,
invalidations, three-class Brier score and absolute magnitude error, as well
as comparisons restricted to targets where every candidate was scored.
Daily aggregates support later session-block uncertainty analysis.
The separate JSONL evidence file records forecasts, outcomes, invalidations
and a completion marker; use a fresh private output directory for each run.
Incomplete runs are not resumable. Do not commit raw prices or evidence.

## Executed development evidence

Isolated Linux Python replay executed using the exact committed core Pi and
RollingTally source blobs and the new replay/test source blobs. Fourteen
targeted kernel and replay tests passed. Ben CLI and full repository regression
require the normal GitHub Logic hardening workflow before merge.

Actual development input: previously inspected early SPY-only EQUS.MINI
ohlcv-1m DBN batch EQUS-20261126-FYGVDRBPGA, 96 sessions Oct 29 2025–Mar 18
2026, 37,080 regular minute closes. Manifest SHA-256
4eaad0a46c433929022048d88aacabff1486d0bb57218b0bf0c7b43fe065b8d1.
Reused the existing research reader's manifest, metadata, exact SPY
publisher/instrument, DBN layout, calendar, price and completeness checks
in a local adapter; no new data or reserved files accessed. Price values
were preserved as decimal strings. The replay was chronologically updated
throughout; the already-inspected last 32 sessions are not independent
out-of-sample evidence.

At a 15-minute horizon, 35,303 matched targets across all five methods:

| Lookback | Window sessions | Matched Brier | Last 32 matched Brier |
|---:|---:|---:|---:|
| pooled | 5 | 0.508848 | 0.506971 |
| pooled | 20 | 0.506890 | 0.505382 |
| 1 | 5 | 0.509490 | 0.507719 |
| 1 | 20 | 0.507061 | 0.505391 |
| 3 | 20 | 0.509534 | 0.507367 |

Lower Brier is better; this is exploratory comparison, not evidence of
statistically reliable superiority, trading profit, or an approved rule.
No sequence method established advantage in this comparison. No method
selected. Further work: verified input adapter to unified data; other
features/reset hypotheses; candidate-specific and matched coverage,
calibration, uncertainty and independent tests; durable online recovery;
Carnac interface; realistic cost and paper acceptance. Preserve reserve.
