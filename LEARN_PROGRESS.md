# MIDAS LEARN progress

## FMP-H06 status — January 1, 23:08 Central: GREEN progress; RED completion

Read-only verification at **2027-01-02 05:08:02 UTC**: committed cursor accounting shows **26,900,000 scanned**, **26,899,310 inserted**, and **690 rejected**, all recorded rejections for `nonpositive_volume`. Source files **0 completed / 68 configured total**, with one source started. The original process **PID 8716** remains running with the exact recorded Python312 load-only command. `load-report.json` **does not exist**; stderr is empty. The committed scan count has advanced from 14,700,000 at the preceding verification, confirming continued progress across sessions.

**GREEN for ongoing load progress only; RED for completed dataset readiness.** Total record workload is not established, so no overall completion percentage or ETA is estimated; file-count completion is not proportional to record-processing work. The configured 157 dates do not prove observed coverage. Remaining prerequisite for pattern evidence: final load report, completed source accounting, actual historical session coverage and quality validation. Loader left untouched; no interruption, restart, duplicate, discovery, or market-row disclosure. Stop after this verification; further acceptance remains pending. Usage allowance unavailable.

## FMP load verification — January 1 Central: GREEN advancing; RED dataset readiness

Owner-requested verification only, performed January 2 at 03:58 UTC (January 1 Central). Refreshed main AGENTS.md/OpenIssues.md and recovered the existing private launch record. The clean detached research checkout remains at the H06 pinned code; no implementation edits. Authorized Windows process inspection confirmed the sole matching FMP loader is original **PID 8716**, using the recorded Python312 executable. No duplicate or restart was launched.

Two separate read-only SQLite checks in this verification showed committed `load_cursor.ordinal` advancing from **14,650,000 to 14,700,000**. At **03:58:55 UTC**, `complete=0`, aggregate accounting was **14,699,610 inserted + 390 rejected = 14,700,000 scanned**; recorded rejection reason was `nonpositive_volume`. No duplicate/conflict counter was present in this partial cursor accounting; final archive accounting is pending. Earlier H06 evidence was 200,000 committed records. Stderr was empty at inspection. `load-report.json` is absent, and no source-completion cursor was observed. These are partial loading counts, not final usable dataset counts or complete historical coverage.

**GREEN:** existing independent loader continues committing actual archive data. **RED:** complete 157-session dataset readiness, final source completion/accounting, observed extended/core session coverage, prior-close availability and measurement-quality limitations remain unverified while loading continues. No full-data validation scan was started against the active writer. This advances the prerequisite for historical pattern evidence without claiming discovery or profit. Following the owner's running-loader branch, stopped after advancement verification and left Python running. Next: recover final load report and validate actual 157-session coverage and the 100/57 chronological split after completion; no discovery before separate authorization. Private quarantine and market rows remain local. No SPY, production, trading, spending or source changes; usage allowance unavailable.

## FMP-H06 — January 1: GREEN for independent load progress only

Codex executed only the authorized load phase from a clean separate detached checkout `fmp-h06-20270101` at pinned merged commit `fd7035ecbef018e36d048cc040c13cd081156ca9` (PR #117). Refreshed current main directions; no code changes or repeated diagnostics/tests. Existing Python312/Databento import succeeded, source root remained present, approximately 5.35 TB disk space remained available, and authorized Windows process inspection found no competing FMP writer.

Hidden independent Python process **PID 8716** launched with `-u -B -m research.fmp_historical --root C:/PremarketResearch/data/raw/EQUS.MINI --output C:/Dev/midas_data/fmp-historical-v5 --phase load`. Private `launch.json` records executable, arguments, checkout, pinned commit and UTC start; `stdout.log`, `stderr.log`, configuration and `archive.sqlite3` remain in that output directory. A subsequent separate read-only SQLite connection verified committed `load_cursor.ordinal=200000`, `complete=0`, with aggregate counts `inserted=200000, scanned=200000`; stderr was empty at that check. This proves actual committed progress after the launching command returned, not merely process creation. Prior v4 output and failure evidence remain unchanged.

This removes the initial loading blocker toward cross-symbol historical evidence; it does not establish complete archive coverage, discovery, predictions, executable outcomes or profit. **Remaining evidence / next action — ChatGPT acceptance after deterministic completion:** recover the existing process/checkpoint and `load-report.json`; verify final usable/rejected/conflicting/duplicate accounting, source completion and observed session coverage before separately assigning discovery/replay. Codex stopped at the authorized launch-and-cursor condition with Python left running; no further polling, acquisition, SPY interruption, production or trading changes. Usage allowance is not exposed.

## FMP-H04A — January 1: RED, first failing record not reached within bounded diagnostic

Performed one read-only DBNStore scan using the existing Python312 interpreter and Databento SDK `0.90.0`, from the clean pinned checkout `a130f3cec3d3e4cc1def1296ca28fb94ed34da82`. Used the prepared module's `files()` ordering and exact six validation predicates after its integer conversions. Bound was 1,000,000 records or 20 seconds of scan time, whichever came first; stopped at the record bound.

Actual diagnostic result: `bounded_scan_stopped`; source filename `2026-03-19_2026-07-29.dbn.zst`; 1-based record ordinal **1,000,000**, total scanned **1,000,000**. No predicate failure was encountered in that prefix. The first failing record, its predicate counts and field types remain unestablished; do not infer validity of the remaining archive or a cause for H04. No later files were scanned. The original import failure and output remain preserved.

**Next action — ChatGPT:** specify a separately authorized bounded continuation/diagnostic capable of reaching the failure, without repeating this unchanged scan. Codex stopped at the explicit bound, did not restart discovery, edit code, download files, write the archive, expose raw records or touch SPY. No source-validation correction is justified by this negative prefix alone. Remaining usage is not exposed.

## FMP-H04 — January 1: RED, prepared v4 import rejected source OHLCV

Executed only FMP-H04 from separate detached checkout `C:/Users/Lonnie Spears/OneDrive/Documents/ChatGPT/Midas/fmp-h04-20270101`, exact merged commit `a130f3cec3d3e4cc1def1296ca28fb94ed34da82` (PR #116). Existing Python312 successfully imported Databento; the project venv lacked it, so no package was installed. Both required source deliveries exist (initial combined archive and 67 later files); C: had approximately 5.36 TB free. Elevated process checks found no existing v3/v4 FMP worker before launch. No prior v4 output existed.

Launched independent hidden Python process PID 35876 with `-u -B -m research.fmp_historical --root C:/PremarketResearch/data/raw/EQUS.MINI --output C:/Dev/midas_data/fmp-historical-v4 --phase discovery`. Private `launch.json`, `config.json`, `stdout.log`, `stderr.log`, and SQLite output are preserved in that output directory. The process initialized configuration and archive storage, then exited. Actual traceback: `research/fmp_historical.py:84`, `import_archive`, `ValueError: Invalid source OHLCV`. No completed import was printed and no dated checkpoint or day100 freeze exists. Subsequent elevated process check confirmed no FMP worker remained. This is an actual source-validation failure, not a completed discovery run or demonstrated learning result. The triggering row/field was not exposed or diagnosed; no raw data was streamed into AI.

**Next action — ChatGPT:** review the prepared importer validation against actual authorized DBN semantics and supply an approved correction or precise diagnostic procedure. Codex made no code changes, no unchanged retry, and stopped at this blocker. Preserve this failed-run evidence for any corrected resume. No 57-session replay, provider calls, purchases, schedule changes, SPY interruption or trading. Remaining usage is not exposed.

## FMP-D01 — December 31: RED, 30-session historical ranking source unestablished

Codex refreshed the active assignment and pinned PR #111 runbook. Reused the prepared loader already preserved in `midas-opportunity` on `research/opportunity-first-local`; its Git blob `c5d12489feba6a5732756dbf19f444f57ed1f951` exactly matches `dc6c886317699b26c0cc4c28360b587255116faf:research/webull_stock_backfill.py`. Existing untracked prepared files were preserved. No code changes or repeated archive inventory.

Executed the documented plan-only command using the existing venv, database `C:/Dev/midas_data/webull-evidence.sqlite3`, universe `C:/Dev/midas_data/stock-backfill-universe.json`, end date `2026-12-30` and 30 days. Actual result: `backfill_stopped`, `FileNotFoundError`, `order_authorized=false`; the universe path independently returned absent. No provider call or database write occurred.

The saved private C03 evidence establishes that the inspected all-symbol archive ends October 31 exclusive and the older candidate report refers to March–July, outside the requested November 17–December 30 period. Previously recorded discovery captures cover only December 22, 23, 24, 28, 29 and 30; their payloads were not extracted in this run, and neither 03:00 ET availability nor a market-wide ranking denominator is established. Those captures and existing evidence remain preserved separately; no partial/full candidate manifest was fabricated. Other requested sessions remain unknown, not zero-candidate days. Existing source/coverage evidence is insufficient; provider entitlement denial has not been established.

**Next action — ChatGPT coordination:** identify an authorized historical ranking source covering all 30 dated 03:00 ET lists, or a complete point-in-time historical universe plus appropriate data and prepared reconstruction procedure. PR #111 loads bars only after that prerequisite; PR #106 current-session ranking cannot fill historical lists. FMP-D02 was not started. SPY learning was untouched. No software development, orders, purchases, runtime restart or unrelated work. Remaining usage is not exposed. Codex stopped at the source blocker.

## C03 — December 31: RED, historical stock-universe prerequisite not recovered

Bounded filename/metadata/index inspection found no usable `C:/Dev/midas_data/stock-backfill-universe.json` for November 17–December 30 (30 completed sessions). No factual manifest was fabricated. This means the requested universe is unestablished, not that qualifying stocks were absent.

The existing all-symbol EQUS.MINI job `EQUS-20261126-M3NQCLVH4Q` is OHLCV-1m, with query coverage July 29 through October 31 exclusive; its November download/job name does not provide November observations. Existing candidate-ranking report metadata was generated July 29 and references March–July source data. Targeted existing-root filenames did not identify an applicable historical universe or dated instrument-definition manifest, or a matching TWOWS artifact; this is a bounded lookup, not a claim no such file exists anywhere.

Read-only collector schema/index evidence shows `captures(received,category,symbol,kind,status,payload)`. Requested-period US_STOCK/discovery records have `eligibility_unverified` status and the indexed symbol is solely **PREMARKET**, a batch label, not an individual stock. Individual symbols therefore cannot be recovered from that index. Raw payloads and market rows were not read. Reuse the previously documented six retained discovery dates (December 22, 23, 24, 28, 29, 30); the prior inventory provides no discovery evidence for the other 24 requested sessions. Dated public float, float-as-of, prior-close date and cutoff/input availability remain separate missing eligibility evidence.

**Smallest existing source to consider next, not executed:** an explicitly assigned extraction of only dated symbol/instrument identity and provenance from existing local `webull-evidence.sqlite3 captures.payload` for US_STOCK/discovery. It could supply a partial candidate list for the retained dates without provider calls. Preserve missing dates as no supplied evidence, not no market candidates; never apply later winners to earlier days or claim a complete market-wide denominator. The full 30-day historical universe still lacks an identified applicable source.

Private evidence: `C:/Users/Lonnie Spears/OneDrive/Documents/ChatGPT/Midas/fmp-verification-20261230/C03-universe-metadata-evidence.json`, including source paths/hashes and exact coverage limitations. Backup access initially failed in the sandbox; an authorized filename-only retry found no matching names. A shell quoting error in schema inspection was corrected once; no research software was changed. No PR #111 execution, provider request, SPY inspection/restart, orders, services or spending. **C03 remains blocked for ChatGPT direction; C04 was not started.** Remaining Codex usage is not exposed.


## C02 — December 31: GREEN, actual SPY checkpoints and independent advancement verified

One bounded recovery verified **17 completed dated checkpoint files, July 29–August 20, 2026**, in `C:/Dev/midas_data/opportunity-first-options-gross`. Saved log entries are unique and strictly chronological, with a file for every reported completion. Earliest/latest JSON records parsed successfully and identify their matching dates and `gross_only_replayed` status. This is a verified snapshot, not a claim the entire archive is finished.

The original process **PID 17784**, started December 31 at **18:19:59 UTC**, remains present with the recorded Python312 executable in authorized Windows CIM inspection. The sandboxed Get-Process query did not expose it; that empty result was not a process exit. Checkpoints persisted from **18:20:14 through 18:25:31 UTC**, after C01's initial no-checkpoint check and across the intervening conversation turns. **Independent continuation and subsequent checkpoint advancement are proven.** The process was left running, with no duplicate launch, restart or polling loop.

Exact source files still match every SHA256 in `20261231-121959.launch.json`, including corrected PR #112 head `8be2d2ded3208bb3099cbc734bf41d46c931f584`. Both parsed records have configuration hash `5ce2c01bd0d0afccad33526d80f1cc8d1afb2a3fecc68cba2d3ed4d7a98e1581`, matching the prepared program's version, gross-only costs and documented option configuration. Latest verified checkpoint SHA256: `4e4026868af99c76d34d3d72d5b972d27b1c1335a8e603c5ba33e42380e6cfa3` (`2026-08-20.json`). Private stdout/stderr and launch manifest remain alongside results; stderr was empty at recovery.

Actual records retain learning state and outcomes: the first day contains discovery windows and knowledge changes; August 20 contains learned state and shadow outcomes. **August 20 has no predictions and no next-watch entries.** This verification does not establish actionable predictive performance. Costs and modeled net remain null; actual fills and order authorization are false. Gross-only research is neither verified net profit nor actual trades. No restricted market rows or numerical market-derived returns were published.

**Continuation:** C02 acceptance is complete. Await a fresh explicit ChatGPT assignment; preserve the running process and recover its existing checkpoints before any future execution. No FMP/Jimmy work, code changes or repeated tests were performed. Remaining Codex usage is not exposed.

## Preserved C01 launch evidence

Updated **2026-12-31 12:19 Central**. **C01 GREEN — corrected SPY historical replay launch verified; learning completion and net profitability are not verified.**

The exact prepared PR #112 head `8be2d2ded3208bb3099cbc734bf41d46c931f584` launched as a separate hidden Windows Python process, PID **17784**, from the preserved `midas-opportunity` checkout. The launching PowerShell command returned successfully while Python remained running at the single immediate check; stdout/stderr were empty and **no first dated checkpoint was saved yet**. Persistence across a later conversation interruption and actual checkpoint advancement remain for separately assigned C02. No polling loop or follow-on assignment was started.

Private evidence: `C:/Dev/midas_data/opportunity-first-options-gross/20261231-121959.launch.json` records UTC start time, PID, Python executable, working directory, exact arguments, source commit and file SHA256 values. Matching `20261231-121959.stdout.log` and `20261231-121959.stderr.log` retain output. Immutable daily results belong in that same directory.

Executed command with existing Python312: `python.exe -u -B -m research.opportunity_first_replay --kind option --option-root C:/PremarketResearch/raw/OPRA.PILLAR/WP2H --option-decoder C:/Dev/midas-decide/research/learn_option_quotes.py --gross-only --output C:/Dev/midas_data/opportunity-first-options-gross`. No equivalent process or output checkpoint was found before launch. Prior PR files matched their saved source manifest and were preserved under `opportunity-replay-20261230/pre-corrected-112` before exact corrected files were restored.

This supersedes the earlier SPY launch blocker below: corrected integer timestamps and explicit gross-only mode are now used. Costs remain unknown, never assumed zero; gross observations are preliminary and net-profit estimates remain unresolved. Existing research and collectors were preserved. No software development, repeated tests, FMP work, provider acquisition, orders, runtime activation, new schedules or spending occurred. Actual remaining Codex usage is not exposed.

**Exact continuation, only after fresh assignment:** C02 recover PID/config/logs and dated JSON output from the above directory; verify the first actual checkpoint and subsequent independent progress without restarting completed days or duplicating the writer. Leave the launched local process running.

## Preserved earlier evidence — December 30 (superseded SPY launch status)

Updated **2026-12-31 04:37 UTC / December 30 22:37 Central**. **RED — new historical backfill/replay has not started successfully; no new learning checkpoint or profit result.** Latest execution-only instructions were retrieved directly from OpenIssues.md on main. Prior catalog/research work is preserved and is not the new opportunity-first learner's state.

## Opportunity-first execution — exact local blockers

The prepared PR #111 and #112 files were recovered unchanged in `C:/Users/Lonnie Spears/OneDrive/Documents/ChatGPT/Midas/midas-opportunity`; source hashes are saved in sibling `opportunity-replay-20261230/source-manifest.json`. No new algorithm or production change was made. A bounded Windows process check found no running opportunity-first replay, stock backfill or authenticated probe. The new local output directory has no dated replay result. Independent process persistence and checkpoint advancement therefore remain RED, not verified by an old catalog or successful test.

**SPY — stopped before decoding.** The actual prepared PR #112 option loader fails at `research/opportunity_first_sources.py:94`: `day=q["start"][:10]` → `TypeError: 'int' object is not subscriptable`. Existing OPRA metadata uses integer start timestamps. The failure was reproduced with the approved archive and pinned PR #103 decoder, without reading raw quote files. This is an input-adapter defect, not missing raw option data. The documented `C:/Dev/midas_data/option-costs.json` is also absent; no cost/cohort/universe JSON was found in the targeted existing data-root lookup. Current instructions require actual documented assumptions and forbid synthetic costs. No arbitrary or zero cost model was substituted.

The reusable source inventory remains 67 archived exact-SPY 0DTE sessions, July 29–October 30. The six already cached sessions are stored as `*.measurements.json.gz` with canonical quotes and measurements; they are not the prepared normalized-loader envelope/naming convention. No cache conversion or adapter rewrite was introduced under the execution-only restriction. Earlier availability/gap limitations in later collected option observations remain; no later incomplete session was admitted as complete.

**Smallest SPY next action — ChatGPT:** correct/review the integer-date adapter or provide the compatible cache adapter, and supply the documented cost configuration. Then Codex can invoke the unchanged opportunity-first learning engine oldest-first and verify a real immutable daily checkpoint. Exact reproduction and PR head are in OpenIssues.md. First new replay date remains July 29; no dates were skipped, interpreted by Codex, falsely completed or used to initialize the new method from the old catalog.

**FMP — plan-only blocked.** Executed the prepared PR #111 documented plan command with existing database, `--end-date 2026-12-30 --days 30` and documented universe path. It returned `backfill_stopped / FileNotFoundError`: `C:/Dev/midas_data/stock-backfill-universe.json` does not exist. No provider call or data write occurred. There is also no dated stock opportunity cohort/cost configuration. Historical float, prior-close date, cutoff-time price/gain and comprehensive 03:00 ET universe are not established by the stored ranking captures. Today's/later winners were not substituted for historical eligible candidates.

The interrupted PR #106 result is preserved at `fmp-verification-20261230/authenticated-probe-private.json` and its summary. It records `RuntimeError` at December 30 15:09:38 UTC, with no recorded ranking/snapshot call. Its sanitized main failure does not distinguish guard acquisition from provider initialization. Do not label it an entitlement denial without HTTP evidence. At this refresh it is outside the permitted premarket/regular diagnostic session, so no live-ranking retry occurred. Existing collectors/services were not stopped or reconfigured.

### Requested stock data — retained storage by trading date

Read-only indexed/grouped checks of the existing collector journal distinguish capture records from canonical bars. The requested 30 completed exchange sessions are November 17–December 30. Capture counts below are **stored discovery messages**, grouped by Eastern receipt date (UTC−5 throughout this interval), all `eligibility_unverified`; they are not unique stock bars or eligible stock-days. Empty storage does not mean no qualifying market stocks existed.

| Requested trading date | Stored stock discovery capture records | Unique canonical US_STOCK bars | Symbols with canonical bars | Verified eligible stock-days |
|---|---:|---:|---:|---|
| 2026-11-17 | 0 | 0 | 0 | Unknown |
| 2026-11-18 | 0 | 0 | 0 | Unknown |
| 2026-11-19 | 0 | 0 | 0 | Unknown |
| 2026-11-20 | 0 | 0 | 0 | Unknown |
| 2026-11-23 | 0 | 0 | 0 | Unknown |
| 2026-11-24 | 0 | 0 | 0 | Unknown |
| 2026-11-25 | 0 | 0 | 0 | Unknown |
| 2026-11-27 | 0 | 0 | 0 | Unknown |
| 2026-11-30 | 0 | 0 | 0 | Unknown |
| 2026-12-01 | 0 | 0 | 0 | Unknown |
| 2026-12-02 | 0 | 0 | 0 | Unknown |
| 2026-12-03 | 0 | 0 | 0 | Unknown |
| 2026-12-04 | 0 | 0 | 0 | Unknown |
| 2026-12-07 | 0 | 0 | 0 | Unknown |
| 2026-12-08 | 0 | 0 | 0 | Unknown |
| 2026-12-09 | 0 | 0 | 0 | Unknown |
| 2026-12-10 | 0 | 0 | 0 | Unknown |
| 2026-12-11 | 0 | 0 | 0 | Unknown |
| 2026-12-14 | 0 | 0 | 0 | Unknown |
| 2026-12-15 | 0 | 0 | 0 | Unknown |
| 2026-12-16 | 0 | 0 | 0 | Unknown |
| 2026-12-17 | 0 | 0 | 0 | Unknown |
| 2026-12-18 | 0 | 0 | 0 | Unknown |
| 2026-12-21 | 0 | 0 | 0 | Unknown |
| 2026-12-22 | 450 | 0 | 0 | Unknown |
| 2026-12-23 | 897 | 0 | 0 | Unknown |
| 2026-12-24 | 194 | 0 | 0 | Unknown |
| 2026-12-28 | 941 | 0 | 0 | Unknown |
| 2026-12-29 | 912 | 0 | 0 | Unknown |
| 2026-12-30 | 945 | 0 | 0 | Unknown |

No canonical stock oldest/latest timestamps exist in this requested range. Retained ranking payloads include symbol/instrument ID, price, pre-close, last-trade time and change ratio, but explicitly lack dated public float, float as-of, previous-close date and input-availability evidence. Those missing fields leave the qualifying-stock denominator unknown. SPY ETF and option observations are excluded from this table. This is storage/operation metadata, not licensed price publication.

### What executed, what did not, and continuation

Prepared-code verification completed without code changes: PR #111's focused checks passed; PR #112's provided tests reached a Windows temporary SQLite cleanup `WinError 32` in the stock adapter test. The option loader's actual integer-date failure above is separate. These are diagnostics, not completed historical learning days or acceptance of the full pipeline. Exact code defects are handed back to ChatGPT in OpenIssues.md under the refreshed no-coding restriction; no fixes, new tests, broad review, repeated raw decode or new research program followed that refresh.

No historical predictions, confidence updates, modeled buy/sell outcomes, hypothetical net profit, missed-window review or next-day trading watch have been produced by the new replay yet. Those remain pending until an actual day finishes. No synthetic trading outcome, prior catalog result, or mere source-file preparation is reported as WORKS or SUCCESSFUL. Historical news remains excluded; Max's independent forward news/blind-spot work is untouched.

**Continue independently by strategy:** SPY needs the prepared input-adapter correction and actual cost manifest; FMP needs a factual authorized historical universe plus verified existing access and dated cohort evidence before its bounded pilot. Preserve all current files, logs and prior results. No new expenditure, orders, runtime activation, scheduler or service changes. Remaining Codex allowance is not exposed by the interface.

## Preserved prior completed work

Updated **2026-12-30 14:53 UTC**. **GREEN — bounded multi-pattern catalog completed and audited. RED — independent predictive validation, numerical redistribution permission and verified FMP cohort. Profitability not evaluated.** Existing six-session batch finished; no next discovery batch or FMP verification started.

## Single-pass multi-pattern catalog — completed December 30

Recovered the existing checkpoint rather than restarting. The saved batch had already completed **August 26–September 2, 2026**, all six option sessions. Exactly **one successful raw-data decode per included source/day**, six total; zero raw decodes during the resumed catalog audit. The metadata timestamp preflight failure happened before any raw decode. Kept the existing discovery method, source code and frozen calibration unchanged. No inventory repeat, new acquisition, package installation, service changes, orders or DECIDE/TRADE work.

### Catalog capability and findings

**GREEN — multiple-pattern catalog and later-day recognition:** the local machine-readable catalog contains **1,976 candidate-definition records**, not a single selected pattern. It retains every observed numerical, combined, exact-sequence and approximate-shape candidate, including unreplicated definitions, failed comparisons, excluded overlaps and unresolved outcomes. Multiple definitions recur on later days. Record counts are research-artifact bookkeeping, not independent market replications. Exact recurrence/score totals, outcome probabilities and movement distributions remain local under the numerical-sharing restriction below.

First day supplied empirical quartile cuts and nearest-shape prototypes. Subsequent days recognized frozen definitions, scored available outcomes, then updated accumulated evidence after the entire session. New discrete definitions were cataloged at first observation and scored only on later days. Searches used absolute dollars/native displayed size, percentages and ratios, acceleration, run duration, elapsed time, expanding volatility/mean/range context, all numerical singles/pairs, observed two/three-move sequences, and normalized approximate shapes at 3/6/12-move scales with shape/context combinations. These are bounded search settings, not trading settings or exhaustive coverage. Original magnitudes and durations remain available. PI-001 is preserved as an underlying-SPY reference; its parameters or success were not transferred to options.

Recognition and outcome fields are separate. Outcome is the first subsequent bid change within the same uninterrupted exact-contract/day segment: direction, signed/absolute dollar and percentage movement, and elapsed minutes. No change before a gap/session end is unresolved. No trade entry/exit, P&L, costs or profitability calculation. Existing news cannot establish aligned historical coverage for this slice; news stays unknown, and no news relationship was fabricated.

**RED — independent predictive validation:** internal exploratory flags compare direction Brier and magnitude/duration absolute error against matched earlier-day pooled, clock-only, recent-absolute-magnitude and joint-context baselines. The catalog retains all scores and failures. Identical whole-day sign flips preserve shared daily effects across candidate/metric hypotheses; only five later days and 32 possible permutations are available. Those flags are exploratory, dependent and assumption-sensitive, not that many independent discoveries or verified future predictors. Remote review, stronger null calibration and new-day evidence remain outstanding. Profit status is explicitly `not_evaluated` for every candidate.

**RED — general shape-recovery completeness:** the initial synthetic checks passed prefix causality, event/gap handling, affine shape invariance, generic shape detection and narrow null checks. An additional diagnostic found the fixed coarse-prototype method missed a repeated planted six-step motif. That failure is preserved in `synthetic_exception.json`, not hidden or repaired by changing this completed batch. Observed recurring shape matches remain cataloged, but the method is not an exhaustive motif detector. Repeated/flat quotes also lack independent quote-age certification.

The catalog audit reproduced recognition membership from cached measurements solely to save exact occurrence indexes and reconcile accounting; it did not refit, rediscover, rescore or reread raw archives. Verified all daily denominators, unresolved/histogram totals, input-to-outcome overlap exclusions, contract counts and exact recognition/target clock links. Expanding indicators and contracts sharing SPY shocks remain dependent. A cache-loader check replaced raw decoding with a raising stub and succeeded. This is local research capability, not production deployment or full-system acceptance.

### Stable references, permitted publication and local evidence

Frozen namespace: `SPY0DTE-2026-08-26-1c6a93d29f10`. Each global ID is namespace plus local pattern ID; recalibration must not silently reuse the same namespace. Representative catalog references below identify types, not selected winners; every record is documented locally in PATTERNS.md.

| Local ID | Search family | Status |
|---|---|---|
| `OPT-034215184c63` | Numerical condition | Later-day recurrence cataloged; numerical evidence local |
| `OPT-006754019c1f` | Combined numerical condition | Later-day recurrence cataloged; numerical evidence local |
| `OPT-00323747456b` | Observed two-sided sequence | Later-day recurrence cataloged; numerical evidence local |
| `OPT-0032b5e79501` | Approximate normalized shape | Later-day recurrence cataloged; numerical evidence local |

**Numerical sharing remains RED.** No source-specific grant for new OPRA-derived numerical distributions has been established. This publication contains procedure, operational catalog bookkeeping, validation dispositions, opaque references and artifact hashes, not licensed quotes, contract examples, fitted price thresholds or new probability/movement distributions. Detailed numerical support and the internal exploratory-flag totals remain local; previous publications are not broader redistribution authority.

Evidence directory: `C:/Users/Lonnie Spears/OneDrive/Documents/ChatGPT/Midas/multi-pattern-20261230`. `options_catalog.json` is the complete machine-readable catalog; `PATTERNS.md` automatically documents every candidate; `REPORT.md` explains findings and limitations; `CATALOG_SCHEMA.json` defines clock units, score ordering and lineage access. Separate `fmp_catalog.json` records the unverified-admission blocker. `summary.json`, `calibration.json`, `learning_state.json`, `protocol.json`, `checkpoint.json` and `catalog_audit.json` retain counts, frozen definitions, cumulative evidence and the audit. Per-day `*.measurements.json.gz` retains canonical quotes and reusable causal measurements; `*.occurrences.json.gz` maps each pattern to exact row identities in hash-pinned caches. Each occurrence carries the contract, recognition time, target endpoint or unresolved label. Daily results retain full outcome distributions, failures and equivalence checks. All artifacts have local SHA256 records; no raw/processed market rows were uploaded.

- Catalog SHA256: `604be5bc769bd1bf1e1522b77e08b26cbb74ffde1a60d3fb62785b4d2460d2ab`.
- Local report SHA256: `54c7181e434b2dac3adabd11fccf9a3cb2e8ff45dfe6d17a7c40637b164f1a9f`.
- Catalog audit SHA256: `8e8cb31fcfa6921116f4f956524f116ae4214ba3bee7514e1a6483e1aff32105`.
- Unchanged batch source SHA256: `38848e3517d847704846b6b700fe8ba85afb6699d39ddef9acde9edf4761c1d0`.

### Exact continuation and next priority

**Options checkpoint:** completed through **September 2, 2026**; next source is **September 3**, zero-based archive index **26**. Preserve calibration and accumulated learning state, and use existing caches for additional calculations. The completed `batch.py` has fixed `[20:26]` bounds; it is not a general resume command. Do not restart it from day one, decode these sources again, change the frozen method, or relabel already evaluated days as unseen. No further option batch is started by this handoff.

**FMP remains separate and RED:** no verified qualifying stock-day cohort or across-qualifying-symbol validation was produced. Existing evidence lacks dated float/admission lineage; generic stock rows were not relabeled FMP. Catalog documentation is now complete. **Next owner priority is authenticated Webull FMP verification using the existing account and draft PR #106, within permitted hours and existing restrictions.** It was not performed during this batch. Preserve ChatGPT-owned PRs #107–110 and cost-review work; no merge, deployment or duplicate evaluation here. No additional spending, infrastructure, runtime changes or trading authority. Stop this bounded discovery assignment.

## Earlier completed research and inventory — historical

## Bounded option-holding discovery — completed

**Decision:** reject the selected holding/filter candidate in this tested form. Its subsequent completed gross expectancy is negative, every validation session has negative aggregate closed gross, and its probability forecasts worsen the comparable unfiltered baseline. Holding improves slightly over a next-quote exit at identical entries, but does not cross zero gross expectancy. This is a mathematically supported negative result, not a claim that all option patterns are unprofitable. No rule was promoted.

### Data and experiment

Reused the existing unfinished holding logic and PR #103 exact-contract decoder. Examined the first **20 existing daily OPRA CBBO-1m deliveries, July 29–August 25, 2026**, from `C:/PremarketResearch/raw/OPRA.PILLAR/WP2H`: same-day SPY option identity, regular-session interval-end time, bid/ask and nonzero displayed-size eligibility. The existing manifest/hash, mapping, ordering and invalid-quote checks ran. Invalid observations cause gaps; no interpolation. No repeated inventory, failed next-minute suffix rerun, acquisition, service change, orders or DECIDE/TRADE edits.

Ten earlier sessions, July 29–August 11, supplied candidate selection. Ten later sessions, August 12–25, supplied chronological evaluation. The first training session supplied its eight most frequent observed one/two-movement motifs and median feature cut points. Exhaustively paired those motifs with seven entry-filter representations: none, absolute spread, relative spread, absolute bid-move magnitude, relative magnitude, and two mixed absolute/relative filters. Thus the search budget was 448 candidates, not 448 independent confirmations. Dollar features preserve per-unit units; relative spread uses current ask and relative movement uses previous bid. No fixed holding duration, preferred direction or manually chosen market-value cut point.

The slice size, median resolution, motif budget and maximum sequence length are bounded design choices, not evidence that those choices are optimal. Entry/exit/feature definitions and cut points were frozen before later validation. Selection maximized equal-session mean premium-normalized gross outcome, charging unresolved entries a full premium loss for conservative ranking; all training sessions had to contain entries. The best ranked candidate was already negative in training and was carried forward as a negative-result check, not promoted as promising. Other candidates were not all independently validated.

An entry occurs at sampled ask when the observed entry motif and frozen filter match. Exit is the first subsequent matching exit motif, entirely after entry, at sampled bid. At most one open episode per exact contract and candidate; after the first gap while open, that contract/candidate stops with an unresolved outcome. Session-end open positions remain unresolved, never assumed expired, closed or held overnight. Details of the selected data-derived motif and numerical cuts are retained locally under the sharing restriction below. No imposed premium cap: this exploratory universe is not a risk-admitted policy.

### Mathematical evidence and validation

**GREEN — calculation and causal replay:** local report records every eligible entry, profitable/loss/flat completion and unresolved gap/end outcome; conditional mean gain/loss, gross expectancy, all-entry missing-outcome probability bounds, duration, premium exposure, sampled adverse excursion and daily recurrence. No missing outcome is deleted or scored as a win. Expected gross uses `100 * (exit_bid - entry_ask)` under an explicit standard-contract scenario. Completed win rate is wins/completions; missing-label bounds are wins/entries through (wins+unresolved)/entries, not confidence intervals. Conservative all-entry dollars subtract the full unresolved entry premiums. Trade totals are not a portfolio P&L or deployable simultaneous capital requirement.

**RED — selected profit hypothesis:** negative completed gross expectancy and negative conservative expectancy. The reported closed-only break-even round-trip cost is negative: for any nonnegative additional cost `c`, expected completed net = expected gross minus `c` remains negative. Net-profit probability remains unverified, because executable latency, size semantics, multiplier admission and actual fees/slippage/operating allocation are missing. Sampled bid/ask crossing is already included in gross; other costs are not silently set to zero.

**RED — incremental prediction:** selected and unfiltered same-motif probability estimates are scored on exactly the same completed validation outcomes. Probabilities use only earlier sessions and are updated after an entire evaluated day; selected entry/exit rules and cuts remain fixed. Local Brier difference and its descriptive session-block interval are positive (worse). The economic comparator exits at the next contiguous quote after the identical entry; its different duration is explicitly not risk-equivalent. No-trade gross is zero before operating allocation.

Support and uncertainty use distinct sessions, not individual overlapping contracts as independent replications. The local results preserve all episodes, but resampling moves all contracts and observations in two-session blocks together. Ten validation sessions give limited regime coverage; those intervals do not prove broad significance. This archive was previously examined for different hypotheses: this is chronological historical replay, not untouched prospective evidence. Outcomes are now incorporated in the saved next-learning state and cannot be reused as unseen validation.

Verification: focused synthetic checks cover first-event exit, no future-best exit, entirely post-entry exit motifs, gaps, unresolved accounting, nonoverlap and prefix invariance. Independent accounting reconciles all training denominators and validation episode totals and reconstructs every forecast from preceding sessions. A fresh decode/replay of the first validation session matched every saved metric and its source digest. Only documentation is published; no production-code change or product-regression/operational acceptance is claimed.

### Publication boundary and local reproducible evidence

**RED — numerical redistribution permission:** source-specific permission for new OPRA-derived price, outcome and probability statistics has not been established. The [Databento agreement](https://databento.com/legal/user-agreement) makes redistribution conditional on applicable provider terms or written permission; checking that public agreement did not establish this account's grant. Preserve the existing restriction. This update publishes research procedure, scope, validation disposition and artifact references, not new numerical market distributions, rows, contract examples or learned price cut points. Prior reports are not authorization for additional disclosure. Numerical support is available locally to the owner; independent remote numerical review remains blocked by that specific permission gap, not by an unperformed experiment.

Local evidence directory: `C:/Users/Lonnie Spears/OneDrive/Documents/ChatGPT/Midas/option-holding-20261229` (outside the Git repository). `REPORT.md` contains the numerical mathematical evidence; `summary.json` includes per-session statistics and final learned state; `validation_episodes.jsonl` retains exact lineage; daily JSON files retain source hashes, rejection counts and all evaluated candidate totals; `protocol.json`, `calibration.json`, `frozen.json`, `training_rankings.json`, `audit.json` and `artifact_hashes.json` preserve the reproducible protocol and audit. Source files remain read-only.

- Local report SHA256: `92309ae1b91a20e0d24954c3dcaece22d68595fbb7c1851eda9fd17c3d5c0f93`.
- Summary SHA256: `f1dcd9d04ee801d7fe57813d999e406a33f015095b3331efd52c9c0fc6a5c055`.
- Experiment source SHA256: `fed855fdb311a17d65c14abccabf6f3975fd1d9faf16652d9fd0d7395c7ef294`.
- Audit SHA256: `9da931b563afcd976817f73ce2b753f95146f679c73d27ac609a062ed78198a8`.

Reproduce from the Midas workspace with the installed Python312 interpreter: `python -B option-holding-20261229/experiment.py`, then `python -B option-holding-20261229/audit_report.py`; focused verification is `python -B -m unittest discover -s option-holding-20261229 -p test_experiment.py`. Uses existing `C:/Dev/midas-decide` decoder; its digest is pinned in protocol.json. The project .venv lacked the decoder; the already installed Python312 had it, and no dependency was added. Reproduction overwrites only this experiment's local result files. Original unfinished research/test files and draft PR #103 remain unchanged.

### Missing evidence and exact continuation — deferred

Need verified fee/slippage/operating-cost inputs; executable quote-age, size and multiplier scope; paths across gaps and actual session-end exits; as-of underlying/news linkage; independently meaningful tick/volume/liquidity semantics. News unavailable here is unknown, not no-news. No acquisition is authorized.

**Next option continuation:** start at the 21st archive session, **August 26, 2026**, using frozen.json and summary.json `next_learning_state` through August 25. The tested candidate is rejected; do not rerun this search unchanged or reuse these sessions as unseen confirmation. A materially changed feature/holding hypothesis may train on these now-evaluated sessions and must freeze before evaluating later sessions. Preserve short-term-stock and FMP-style discovery for subsequent bounded sessions. No automatic next run is scheduled. Collectors, learning services, Operations edits, trading suspension and all risk restrictions are unchanged.

## Earlier inventory and evidence — historical

## DATA accessibility inventory — complete

**Inventory completed December 29, 2026.** Initial table was published first; final bounded read-only check began **23:04:50 UTC**. Earlier research and inventories were reused. No archive replay, new research, new program, purchase, collector/learner change or new service was performed for this assignment. GREEN means only the named availability/access capability is verified; RED identifies incomplete data or access. All four entries are explicit; this assignment stops here.

### Four-dataset status

| Dataset | Available data and storage | Dates and available fields | Latest verified collection | Missing / inadequate data and exact next action (deferred) |
|---|---|---|---|---|
| **SPY options — GREEN local data; RED complete executable coverage** | Historical: `C:/PremarketResearch/raw/OPRA.PILLAR/WP2H`, 67 daily deliveries. Current Webull staging: `C:/Dev/midas_data/webull-evidence.sqlite3`, captures, market_bars, revisions, gaps and collector cycles. Prior derived artifacts: `C:/Dev/midas_data/learn-overnight/opra-full`. | Historical **July 29–October 30, 2026**, CBBO-1m: exact SPY same-day contract/provider mappings, expiry/right/strike, interval-end clock, bid/ask and displayed sizes. Previously audited Webull observations cover **December 21–29**; not a certification of earliest retained record or continuous coverage. Latest history payload fields verified: time, OHLC, volume, trading_sessions, delay_minutes, provider, price_basis, bar_time, received_at and rejected_bars. | Fresh bounded latest-capture sample: option **history received Dec 29 20:59:47.804201 UTC**, stored status `received_unverified`. This is stored history, not independently certified executable quotes. No fresh option snapshot timestamp inferred from it. | Historical interval snapshots do not certify within-minute quote age or fills. Current contract rotation and known gaps prevent complete quote paths. Independent Webull size semantics, costs and latest executable quote certification remain missing. **Deferred next:** establish source-specific derived-release permissions, then verify only the required quote scope/units. |
| **Short-term stocks and holdings — GREEN historical archive/holdings journal; RED current executable/reconciled scope** | Older all-symbol archive: `C:/PremarketResearch/data/raw/EQUS.MINI/ohlcv-1m/2026-03-19_2026-07-29.dbn.zst` (prior recovery evidence). Later all-symbol delivery: `C:/PremarketResearch/data/raw/EQUS.MINI/WP2H/EQUS-20261126-M3NQCLVH4Q`. Current staging: webull-evidence.sqlite3. Private holdings journal: `C:/Dev/midas_data/collector-private.sqlite3`. | Historical all-stock OHLCV: **March 19–July 28** and **July 29–October 30, 2026**; event time, instrument/provider mapping, open/high/low/close, volume. Later manifest explicitly requests ALL_SYMBOLS and ohlcv-1m; October 31 end is exclusive. Holdings fields: mode, account_class, holdings, unsupported; retained historical range **not verified**. | Fresh indexed checks: at least one US_STOCK capture record exists, but **no canonical US_STOCK market_bars row**. Capture existence alone does not establish a successful snapshot. Latest holdings record **Dec 29 23:04:19.029049 UTC**; collector reports zero monitored holdings, not a newly reconciled broker account balance/position statement. | No independently verified current executable stock quotes, dated corporate-action continuity or reconciled account scope. Exact latest successful stock snapshot not established by this bounded check. Historical bars cannot supply spreads/fills. **Deferred next:** classify existing stock capture status and reconcile holdings provenance; verify derived-release permission before sharing additional aggregates. |
| **FMP-style stocks — RED admitted candidate data; GREEN reusable historical price/volume inputs** | Same all-symbol EQUS archives, plus existing `C:/PremarketResearch` scanner code and `reports/research_phase_1/evidence_v1/evidence_report.csv`. Current admission metadata in webull-evidence.sqlite3 collector_cycles. This is an FMP-style strategy inventory, **not a verified FMP-vendor data feed**. | Reusable underlying OHLCV archive spans **March 19–October 30, 2026** as above; prior scanners use price/volume criteria that differ from current admission. **No verified date range for a complete FMP-eligible candidate dataset**. Dated public float, prior-close admission evidence and executable candidate quotes not established. | Latest cycle **Dec 29 23:04:00 UTC**, finished **23:04:20.909958 UTC**: status observed; `US_STOCK_expected=0`; eligibility gap `dated_public_float_and_prior_close_evidence_unavailable`. This does not mean no qualifying stocks existed in the market. | Current candidate eligibility and persistence cannot be accepted from generic historical bars or old scanner outputs. **Deferred next:** verify existing float/prior-close entitlement and dated evidence, then determine eligible candidates; no data acquisition authorized. |
| **News — GREEN configured-source journal; RED comprehensive/control coverage** | `C:/Users/Lonnie Spears/AppData/Local/Midas/Launch/cronkite.sqlite3` observations/poll_history. Downstream: `C:/Dev/midas_data/spy-learning.sqlite3` news_observations/news_probes. Prior historical pilot: `C:/Dev/midas_data/MIDAS_historical_news_pilot.zip`. | Journal ID endpoints: **Dec 13 16:23:37.767935–Dec 29 23:04:35.142984 UTC**, not proof of uninterrupted coverage. Fields: story/source/identity/fingerprint/observed_at; title/excerpt, publication/update clocks, source URL, scope/affected symbols, relevance/freshness, credibility/status, corroboration links; platform/author on applicable records. Existing pilot used 96 early SPY sessions **Oct 29, 2025–Mar 18, 2026**, with historical timing limitations. | Latest observed version **Dec 29 23:04:35.142984 UTC**. Latest source polls all successful: Fed **23:03:39**, BLS CPI **23:04:01**, BBC Business **23:04:19**, BBC World **23:04:29**, Bloomberg Bluesky **23:04:34 UTC** (attempt times). | Five monitored sources are not comprehensive news/rumor coverage. Historical first-seen timing, story linkage and covered-no-event controls remain incomplete. Repeated stories can share price outcomes. **Deferred next:** verify source-specific permitted derived sharing and original availability/control coverage; no new source collection in this assignment. |

### Can ChatGPT independently examine the data?

| Dataset | Available through GitHub now | Direct source access / additional derived evidence | Small permitted example supplied here |
|---|---|---|---|
| SPY options | **GREEN:** this inventory and [previous research report](docs/LEARN_2026_12_29.md). | **RED:** Windows DBN/SQLite files are local; paths do not grant remote access. Additional source-specific derived redistribution permission not verified. Prior published reports are not proof of broader redistribution rights. | Metadata only: **67 daily historical deliveries**, CBBO-1m schema. No new quote or price-distribution export. |
| Short-term stocks / holdings | **GREEN:** this inventory and [prior recovery provenance](docs/WP2A_DATA_RECOVERY.md). | **RED:** no remotely accessible verified row-level stock/holdings dataset. Account records remain private; market-derived release permission unverified. | Metadata only: later ALL_SYMBOLS delivery manifest lists **69 files**, with zero missing/size-mismatched files in the prior reconciliation. Not 69 instruments or a coverage-quality certificate. |
| FMP-style stocks | **GREEN:** missing-input and current collector admission metadata here. | **RED:** no verified admitted-candidate dataset for ChatGPT to inspect; no new permission inferred from old scanner reports. | Operational metadata: latest cycle expects **zero admitted US_STOCK instruments** and records the float/prior-close gap. |
| News | **GREEN:** source-health metadata here and previous derived audit report. | **RED:** direct local journals/articles unavailable remotely; article/excerpt or additional source-derived export permission unverified. No article text republished. | Operational metadata: **five configured feeds**, five latest poll results `ok`. This is not a claim of five independent stories or complete coverage. |

No new market-value aggregate or news-content example is published because source-specific redistribution permission was not established. The examples above are inventory/own-operation metadata. ChatGPT can independently review the committed metadata and existing GitHub reports; it cannot independently query local rows, reproduce analyses from raw data remotely or verify unseen coverage from those reports alone. No remote-query mechanism was built.

### Preserved continuation points — suspended, not next tasks

- Prior research utilities remain in draft [PR #103](https://github.com/lonniespears61/midas_touch/pull/103), head `dd4216753cb0cd4af65d35ac7f6950757c2052fe`, on `codex/decide-replay` at `C:/Dev/midas-decide`. No merge/review or further research performed for this inventory assignment. Existing local regression finished successfully (Cronkite 32, Ben 15, system 458); evidence retained in `C:/Dev/midas_data/learn-overnight/regression-result.json` and regression.log. These are technical continuation facts, not product acceptance.
- The pre-redirect files `research/learn_option_holding.py` and `tests/test_learn_option_holding.py` remain untracked in that worktree. Four focused tests had passed before the redirect; **no historical holding study was run**. Do not resume without a new assignment. They are preserved locally, not included in PR #103.
- Completed prior option/news artifacts remain in `C:/Dev/midas_data/learn-overnight`; unfinished Operations edits remain in `C:/Dev/midas-ops-recovery`. No journal, checkpoint, service or original data changed.
- **Completion / next action:** all four dataset entries are published. Stop this assignment. The deferred actions in the table identify precise dependencies for management; they do not authorize another task.

## Prior operational and research evidence — preserved history

The following checks and findings predate this inventory's final snapshot. Their original timestamps control; they are not new checks or active continuation instructions.

## Collection and processing

| Capability | Status | Verified evidence / limitation |
|---|---|---|
| Market collection running independently | GREEN | Latest observed premarket cycle finished Dec 29 14:03:20 UTC. Collection continued independently after the overnight closure. |
| Dec 28 regular SPY minute bars | GREEN | All 390 canonical minute starts, 14:30–20:59 UTC, stored locally. First-seen values/revisions preserved. |
| Complete quote/option coverage | RED | 18 missing collection minutes recorded on Dec 28; historical bars recovered, historical quotes cannot be recovered. Four interrupted cycles. Option rotation is bounded; not every contract every minute. |
| News collection | GREEN | Five configured sources last polled successfully 14:00:37–14:01:30 UTC. Earlier verified new observation 06:16:31 UTC; 907 observations on Dec 28 UTC. Scope is configured sources, not all news. |
| Existing directional learning | GREEN | Process/progress current at 14:03 UTC. SPY receipt cursor advanced to 14:02:20 UTC; persistent outcome cursor advanced from 2,578 to 3,080. Zero backlog was verified at 06:21; current exact backlog not re-counted. |
| Profit learning | RED | No actual profit-pattern forecast/grade scope established. Directional feedback is not a probability of net profit. |
| Critical alerts / external supervision | RED | Prior actual Telegram deliveries recorded. New/recovered failures are not fully certified by old deduplication records. External heartbeat delivery remains false; restoration was deferred. Current watchdog internal failures empty. Overnight 06:02 news/learning failures recovered by 06:21; original cause unverified. |

At the earlier 06:21 check: stored forecast total 2,588; outcome total 2,578. Ten forecasts lack a stored grade and remain unresolved/pending; they are not counted as successes. No ledger reset or second learner.

## Previous learning activity (suspended)

Completed matched actual-forecast evaluation and the 67-session OPRA sampled option-price study using the existing decoder. Collected news outcomes now audited: 46 prospective completed probes represent only 16 distinct price windows. Next: event-driven holding relationships; no runtime model promotion. Owner now authorizes all historical data for chronological learning: a prediction may use only earlier available information; evaluated outcomes may enter subsequent learning. The older permanently sealed split instruction is superseded for this assignment, not permission for future leakage.

## Latest mathematical discovery

**Previous-move conditioning did not improve this actual sample.** Across 1,280 matched forecasts with identical price observations, pooled Brier was **0.523678** and previous-move-conditioned Brier **0.532356** (lower is better): worsening **0.008678**. Difference was positive in premarket, regular and after-hours groups; only three Eastern sessions contribute, so this is descriptive, not broad significance or a profitability claim. Six unmatched cases excluded explicitly. Original probabilities/scores preserved; no rule or parameter promoted.

**Option sequences also failed their matched baseline.** Across 67 sessions, one-, two- and three-move conditional models worsened gross-positive Brier on every session. Differences: +0.001929, +0.006400 and +0.014079. Only **0.4501%** of 644,572 adjacent quote pairs with entry premium at most $10 were gross-positive before costs. This is a sampled quote study, not fills, net-profit probability or portfolio return.

[Detailed evidence and continuation](docs/LEARN_2026_12_29.md)

## Findings retained

- **Disproved in earlier tested forms:** eight-move count/order direction models; added unsigned volume; range/VWAP joint directional advantage; small-sample opening-to-close intraday momentum reproduction. These findings do not disprove every possible sequence or feature.
- **Useful exploratory lead:** clock plus recent magnitude improved absolute movement forecasts, without establishing direction or trading profit.
- **News:** the prior scheduled-release pilot did not improve directional Brier (0.580111 conditioned versus 0.466537 market-only). Preserve this negative result; no arbitrary news confidence boost.
- **Actual incoming forecasts:** earlier read-only check verified predictions preceded target observations, and learned outcomes included successes, failures and warm-up abstentions. No net-profit claim.

[Recovered research inventory](docs/DECIDE_RESEARCH_RECOVERY.md) · [Existing actual-data limitations](docs/DECIDE_LOCAL_EVIDENCE.md)

## Missing evidence / future data priorities

1. Exact option displayed-size semantics, historical/current transaction costs and modeled operating allocation: needed to translate quote paths into credible net-profit probabilities.
2. Dated FMP public float and prior close; executable stock quotes and corporate-action continuity: needed for stock opportunity and holding studies.
3. Market breadth, imbalance, liquidity/volatility, cross-market/economic expectations, institutional/options positioning and company characteristics: assess incremental predictive value against chronological matched baselines before requesting acquisition. Source/cost/test backlog is documented in the detailed evidence. **No collection expansion tonight.**

## Previous research continuation (suspended)

Use C:/Dev/midas-decide (existing codex/decide-replay branch) for isolated offline research; preserve C:/Dev/midas-ops-recovery unfinished edits. Source journals in C:/Dev/midas_data remain read-only to research. Paired forecast comparison complete. Completed OPRA results are in C:/Dev/midas_data/learn-overnight/opra-full. News audit complete. Next: variable/event-driven holding research. Reuse research/learn_option_quotes.py; complete research-code regression before merge. Keep quote-to-quote models separate from fills; unknown costs remain explicit. Do not reopen DECIDE/TRADE baseline development.

## Activity history

- **2026-12-29 06:21 UTC:** Operational check completed and initial dashboard published. Current market/news/learner processes healthy for their scopes; complete quote coverage and external supervision remain RED. Dec 28 SPY regular bars complete; zero SPY capture backlog. Existing local operational-check.json saved under C:/Dev/midas_data/learn-overnight. No service changes.

- **2026-12-29 06:24 UTC:** Matched actual forecast study completed; previous-move conditioning worse by 0.008678 Brier overall. No adaptive promotion. Native installed DBN decoder verified available; earlier __version__ AttributeError was only a version-property probe, not a decoder failure. Starting actual option-price research.

- **2026-12-29 14:04 UTC:** Published full 67-session option findings and five-day block uncertainty; all three tested conditional models worse than baseline on all days. No promotion. Collector/news/learner active; learner cursor advanced to 3,080. PR #96 audit integration completed; existing branch retained for uncommitted LEARN utilities.

- **2026-12-29 14:06 UTC:** News audit published: 87 probes, 62 completed, 16 completed retrospective windows excluded from prospective support; 46 prospective probes collapse to 16 unique windows. No verified no-event controls or news probability improvement. Research utility regression running; next independent work is event-driven holding.

- **2026-12-29 — GitHub integration:** PR #104 and #105 passed regression and merged. Existing Cronkite context rejects incomplete poll windows as no-event controls; Ben exposes bounded matched market-only/news-conditioned outcome comparisons with missing/unscored/mismatched evidence explicit. Code capability GREEN; actual comparison and continuous-service integration RED. No news weighting promoted, no local deployment or fresh collector check performed.

- **2026-12-29 23:05 UTC:** DATA-only inventory completed for all four cohorts using existing evidence and bounded metadata reads. Additional derived-release permissions remain unverified; only inventory/operational examples added. Assignment stopped; collectors and learner untouched.
