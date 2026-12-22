# Cronkite news evidence to Ben

The existing market learning bridge accepts an optional
`--verified-news-journal PRIVATE_CRONKITE_SQLITE_PATH` argument. Use the existing
Cronkite journal with its append-only observation IDs and independently verify
actual feed/clock provenance; no new feeds or provider requests are made.
Keep the news journal and learning ledger private. Never pass fixture data to
a forward-observation ledger. Existing SPY and verified inventory/session
configuration remains required. Cronkite must be running independently;
this consumer does not deploy, schedule or expand Cronkite.

Ben records each source observation with actual detection and publication/
update clocks, attribution, relevance, scope and credibility. Repeated exact
story versions (normalized title/excerpt/status/linked article) are not
independent events. Changed wording or status, including denials, creates a
candidate revision, not proof of a new development. Current Cronkite story
grouping is limited; paraphrases, independent stories and true semantic
corroboration require further research. Manual claims, unknown/filtered
relevance, stale or unknown freshness, and inconsistent clocks are retained
but not automatically studied.

For each eligible version/instrument, freeze a descriptive research window
from the first completed minute strictly after detection to its exact target.
Default horizon 15 minutes; configurable 1/3/5/15/30/60 with
`--news-horizon` (research parameter, not trading rule). If there is not
enough time in the verified session, use the next eligible session with
enough time; no cross-session return is fabricated. The measured return
excludes movement before the reference, including overnight gaps; it does not
measure the entire reaction. Only explicit affected symbols and broad SPY
candidate scope are studied. Actual FMP/holding alias coverage requires
collector/inventory and Cronkite relevance configuration. Use the same
normalized completed bars already read by Pi/Ben, even if their receipt
is delayed. Unavailable exact endpoints remain unresolved; no nearest price
substitution. Research windows may be reconstructed after detection from
already collected time-aligned bars, but are not retroactive predictions.
Record actual scheduling, receipt and evaluation clocks; do not use a result
in a decision made before it was known.

Durable news and per-instrument cursors, immutable version/window identity,
and SQLite transactions prevent duplicate grading on restart. The CLI
ingests news once per poll before reading market captures; bounded backlog or
gaps may leave event windows unresolved. Conflicting endpoint corrections
require reconciliation. Six-calendar-month pruning of added news study rows
does not delete original collector evidence or change rolling price models.
Full backup/retention enforcement remains a local acceptance task.

Ben's daily review reports descriptive news coverage and actual matched
directions, separated from forecast accuracy and prior-day evaluations.
Overlapping windows and multiple securities are not independent observations.
This is evidence collection, not a causal estimate, calibrated news model,
automated weighting, trading strategy or net-profit result. Compare against
matched no-event controls with verified coverage and independent evaluation
before attributing incremental predictive value or changing Pi probabilities.
Broader news collection, cross-story semantic linkage, historical news research,
matched controls, Jimmy's full report and actual local deployment remain pending.
No trading or spending authorized.
