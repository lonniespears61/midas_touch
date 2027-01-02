# FMP historical research v5 — resilient loading, then conditional exits

Existing EQUS.MINI archive only. 100 discovery dates (March 19–August 11);
57 chronological replay dates (August 12–October 30), 2026. No preset
holding duration. Detect apparent 20% overnight/premarket events from
minute highs against previous regular final-minute close proxy. Retain
collapse and non-event controls. Learn cross-symbol price shapes,
movement, volume, range, gap, position return and retreat from observed
peak. Hindsight same-day next-open-to-later-mark opportunities recorded
separately. Initial policy learns signed returns to variable-length observed price-wave endpoints,
including falling/flat controls, estimated from prior sessions; entry clues
must have historical event support, without using later event labels in decisions.
For holding, the signed target compares the next possible sell mark to a later
price-wave endpoint; a positive continuation
estimate holds, nonpositive/unsupported continuation signals a sell.
These are initial bounded research estimators, NOT demonstrated optimal
entry/exit rules or calibrated trade-profit probabilities. No fixed
5/15/30-minute holding periods. Feature lookback scales are observations,
not holding limits. Replay re-evaluates each completed bar; next open
is a hypothetical mark. Mandatory close liquidation is the only time
cutoff, including early closes; no overnight carry. Missing prices
produce unresolved results, not fills. Freeze day100 model and compare
with adaptive model; score all instruments before daily update.
No net cost or actual fills. Oracle windows are not forecast results.
Archive identities, corporate actions, venue coverage and official
close basis are unverified; no full eligibility claim. First date
may lack prior-close proxy. Missing bars are unknown, not zero activity.
No country/float/price admission filters for exploratory research.
No production/collector/SPY changes, provider calls, or spending.

## First task: load data only

Use existing Python/Databento SDK and existing source files, in a separate
preserved checkout. No new spending or downloads.

```powershell
python -u -m research.fmp_historical --root C:/PremarketResearch/data/raw/EQUS.MINI --output C:/Dev/midas_data/fmp-historical-v5 --phase load
```

Default phase is load. Individual invalid OHLCV records are quarantined
privately by source and ordinal, with reason and original values. Valid rows
continue. Identical duplicates are counted once; conflicting valid versions
are both excluded and preserved locally, with a permanent tombstone.
Schema/decode/storage errors remain fatal. No values are fabricated.
Every 50,000 decoded records, bars, quarantine and cursor commit together.
Resume skips already committed records; compressed files may need prefix
decoding, but not reinsertion. Keep v4 output unchanged. Source identity
checks use path, size and modification time, not full content hashes.
Completion writes private load-report.json with source and row accounting,
observed extended/core minutes and prior-close availability by session.
This is observed coverage, not proof of full market data. No discovery
or replay in load mode. Verify source paths, existing interpreter,
disk capacity, no duplicate process; launch via existing detached procedure,
save PID/private logs, and verify cursor progress. If still loading, stop
AI work rather than poll. No Codex code changes. Only permitted aggregate
status in LEARN_PROGRESS.md; never publish private quarantine or market rows.
Separate later assignment may authorize discovery using the same v5 output.
Do not touch SPY or trading suspension.
