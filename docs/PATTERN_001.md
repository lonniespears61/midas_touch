# PI pattern 001 — intraday movement magnitude depends on context

Recorded December 29, 2026. This is a recovered empirical relationship from existing MIDAS research, independently checked at the published aggregate and source-code level, not a new raw-data experiment or trading rule.

## Definition

Cohort: underlying SPY regular-session completed one-minute closes, not SPY option premiums or FMP stocks. A recognition context consists of the elapsed session-clock bin (30 minutes), signed net change over the eight latest completed one-minute changes, and their summed absolute movement. Magnitude groups use earlier-session tertile cutoffs. At recognition time, estimate the mean absolute return over a future elapsed horizon from matching earlier contexts with pooled shrinkage. The original report used 20 pooled prior-equivalent observations and pooled fallback for unobserved groups. This is a conditional movement-size relationship, not an up/down motif, exit rule, or claim of causation. The 30-minute/8-change/group definitions are the original test settings, not required settings for future discovery.

## Evidence and independent aggregate check

Original source: [CLOCK_MAGNITUDE_RESULTS.md](https://github.com/lonniespears61/midas_touch/blob/research/probability-baseline/docs/CLOCK_MAGNITUDE_RESULTS.md) (blob 04605bfdeb37eae7ea10cc872167aa5c85b0a2dc). Reproduction source: [clock_magnitude_probability.py](https://github.com/lonniespears61/midas_touch/blob/research/probability-baseline/research/clock_magnitude_probability.py) (blob 915fdc4262ef362a222091ead36e5e9716328529), [magnitude_probability.py](https://github.com/lonniespears61/midas_touch/blob/research/probability-baseline/research/magnitude_probability.py) (blob f7074ad5518d9c0349385ad906ee9e70185d7cf0).

The original analysis used 96 distinct chronological sessions (64 training, 32 later evaluation), matched outcomes, frozen training-only groups, and whole-session bootstrap uncertainty. Code review confirms distinct ordered days, prior-day training, completed-close feature windows, later outcomes and matched scoring. Source report explicitly labels the evaluation dates previously inspected, so this is exploratory chronological historical evidence, not a pristine holdout.

The published table shows lower mean absolute magnitude-prediction error for joint context than pooled predictions at all six tested horizons. At the 15-minute horizon the reported 5.34% reduction was independently recomputed as (pooled MAE minus joint MAE) / pooled MAE. The original paired whole-session interval for this comparison excludes zero. Joint context also improves on magnitude-only at that horizon, but not reliably on clock-only. Clock-only has smaller point error at 30 and 60 minutes. Directional Brier worsens at the primary horizon. Consult the already-published original table for exact counts, errors and intervals; no new licensed observations or local numerical distributions were exported in this record.

## Owner approval — December 29, 2026

Approved as a mathematical research candidate for both SPY 0DTE options and FMP-style intraday stocks. Independently discover and evaluate context-dependent movement magnitude in each cohort using actual observations, rather than transferring underlying-SPY thresholds, probabilities or results. For options, keep exact contract paths and validate across comparable contracts on later days; for FMP, validate across eligible changing symbols and later days, with dated admission evidence and unseen-symbol evaluation where feasible. Search absolute, percentage and combined representations; clock-only, recent-magnitude-only and joint baselines must remain separate. Recognize patterns before the subsequent outcome, and respect same-day boundaries and verified closing cutoffs for eventual trading application. Retain recurrence, magnitude predictability, direction and profit status separately. This approval is for research use, not a finding of option/FMP profitability or authorization to trade, restart, spend or change DECIDE/TRADE. No new Codex session is launched by this record.

## Acceptance

- GREEN — documented evidence of a context-dependent movement-size relationship in the analyzed underlying SPY sample, with matched chronological aggregate improvement over a pooled baseline.
- RED — fresh independent replication, per-day recurrence/support review from underlying rows, uniquely useful incremental contribution beyond clock-only, and correction for the full search multiplicity.
- RED — same-day SPY option-premium transfer; FMP transfer; news incremental contribution; direction; net-profit utility.

The observed association does not prove a universal law or independently validated tradable pattern. Raw rows and account-specific derived redistribution permission are still unavailable to ChatGPT. Do not claim an independently executed new experiment, or treat all overlapping timestamps/horizons as independent replication.

## Next evidence need

Preserve this finding as a mathematical feature candidate even though it is not independently profitable. Test its precise frozen definition against later, not-yet-used observations and report independent session support. Separately discover recurring shapes and conditional subsequent movement in actual same-day option and eligible FMP stock cohorts, rather than equating underlying SPY movement with options. Compare clock-only, magnitude-only, joint and appropriate null baselines; retain failed outcomes. No new Codex assignment, trading authority, expenditure or DECIDE/TRADE change.
