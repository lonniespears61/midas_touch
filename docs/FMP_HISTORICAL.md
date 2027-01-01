# FMP cross-symbol historical research (January 1)

Offline research only. Existing EQUS.MINI archive; no provider calls, purchases,
broker or trading changes. First 100 exchange dates discovery; remaining 57
chronological replay across all observed instruments. This first increment
learns price shapes, relative movement, volume, range and prior-close gap
combinations, with 5/15/30-minute modeled holding horizons. All observed
matched windows (including non-runners) contribute to gross expectancy.
Separate frozen and adaptive models; update only after scoring a full day.
**Mandatory no overnight holdings:** every modeled entry and exit must occur
on the same Eastern calendar date as the target regular session. The exit
must be at or before that session's regular close (including early closes).
Prior-evening and overnight observations may supply context and event labels,
but no simulated purchase on the previous evening may be carried forward.
Replay decisions are generated from completed prefixes and the known session cutoff, independently of future bar availability. Missing entry or exit bars are unresolved, not silently discarded; unresolved exit blocks further modeled purchases of that instrument that day. The same gate applies to discovery samples and both replay models; gaps do
not imply a fill. A fixed horizon crossing the cutoff is not admitted.
One modeled share/return, no bank sizing, spread, fees or fill claims.
The first available date may lack prior-close data. Do not count missing
extended bars as proof no spike occurred. Historical provider instrument IDs
are provisional, not verified dated symbols or equity-only security types.
Corporate actions and actual venue coverage require verification; observed
20% crossings are apparent price events, not proven split-adjusted returns.
This initial model is a bounded price/volume baseline, not exhaustive
opportunity-first discovery. It does not yet learn arbitrary exit shapes,
news, float or executable costs. Fixed horizons are research defaults only.

Use existing Python/Databento SDK, no package purchase or new feed. In a
separate preserved worktree at the reviewed commit, run:

```powershell
python -u -m research.fmp_historical --root C:/PremarketResearch/data/raw/EQUS.MINI --output C:/Dev/midas_data/fmp-historical-v3 --phase discovery
```

First chunk: launch discovery independently using the existing verified
detached Python launch procedure; private logs and PID/config, verify
first persisted date checkpoint, stop AI work while local job continues.
Archive import may be large; check available disk space before starting.
No duplicate process or overwrite. Import transaction is per source file,
research checkpoint per date. If exact SDK record iteration differs or
source files/space unavailable, report error and stop; no Codex coding.
After discovery completes, separate assignment uses same command with
`--phase all` to resume and replay. Preserve day100 model. Keep source,
market-derived records, and detailed checkpoints private; publish only
permitted aggregate status. Confirm actual archive scope, instrument mapping,
corporate action gaps and venue/time coverage before claiming eligibility
or performance. Do not touch SPY.
