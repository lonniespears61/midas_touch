# Ben's daily prospective review for Jimmy

This is the observation-only Ben section of the owner-approved three-part
daily report. It replaces the dependency on legacy Carnac forecast grading
for the initial read-only milestone. PRs #32, #33, #34 and #29 retain older
paper-specific evaluation/financial reporting work; do not merge those
unrelated execution dependencies to enable this review. Reconcile them when
the separate paper accounting assignment resumes.

Read the existing private prospective evidence database directly in SQLite
read-only mode, using the same XNYS session ordinal convention as the market
learning bridge. For example, with verified local paths:

    python -B -m midas_core.ben_daily_learning_review --ledger PRIVATE_PATH --day 2026-12-21

Use the actual exchange date. An optional offset-aware --as-of reconstructs a
same-day earlier cutoff without including later evaluation timestamps.
A missing ledger is an error, not a verified idle day. An empty ledger yields
no directional finding. Synthetic evidence is explicitly labeled TEST ONLY.
The section includes matured forecasts regardless of probability, abstentions,
unresolved targets, delayed outcomes and a separate count of earlier-session
outcomes evaluated today. It compares recorded Brier scores and magnitude error
on matched scored endpoints of pooled and sequence candidates in the same
instrument/feed/price basis/session/horizon/window. Overlapping observations
are not independent; comparisons are descriptive research evidence only.
No strategy activation, actual trading or net profitability claim.

The structured result retains evidence lineage for technical review; Jimmy
should send only the concise report field, not internal evidence IDs.
This increment does not implement Cronkite or Barry sections, Telegram delivery,
automatic scheduling, operational readiness, full independent validation or
retention enforcement. Those remain pending.
