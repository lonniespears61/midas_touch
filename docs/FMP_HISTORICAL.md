# FMP historical research v4 — conditional exits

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

Use existing Python/Databento SDK, no new feed. Separate preserved checkout:

```powershell
python -u -m research.fmp_historical --root C:/PremarketResearch/data/raw/EQUS.MINI --output C:/Dev/midas_data/fmp-historical-v4 --phase discovery
```

First chunk: check existing source paths, SDK, disk capacity, no duplicate
writer; launch independently via verified local Python procedure.
Keep private PID/config/stdout/stderr, checkpoint per date and import
transaction per source file. Verify actual dated advancement. Stop AI work
after launch/evidence; do not poll a long import. Preserve earlier v3
output separately, never resume it into v4. No Codex coding. After verified
day100 freeze, separately authorize `--phase all` in same output.
Publish permitted aggregates only; no raw/derived licensed records to AI.
