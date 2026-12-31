# Opportunity-first historical learning

**Goal:** discover actual daily profitable buy/sell windows, work backward to
learn clues, and replay subsequent days minute by minute. Distinguish mechanics
(operated as expected) from success (money made). The first offline increment
uses directional prefixes and observed movement magnitude, opportunity-derived
entry/confirmation/exit clues, and several precursor lead times. No paper or
live orders are placed by this program.

## What Codex runs

Run each independent dataset as soon as its valid starting inputs are ready.
Use existing local data and the pre-existing archive decoder; no additional
spend. This branch is independent of collector changes. No new provider calls
are made by this program. Integer epoch-nanosecond archive starts and ISO
dates/aware timestamps are accepted; decoded dates must match the index.

**Actual cost manifest missing:** do not invent one. Use the explicit separate
gross-only SPY research output below to begin chronological price learning
without assuming that trading costs are zero. It uses one contract as a
measurement unit, sampled bid/ask crossing and gross-positive frequency;
net estimates and net-profit confidence stay null, including saved rule
state. Gross-only candidates are not approved trading rules and must not enter
cost-backed replay or forward trade approval. When a verified cost manifest
becomes available, use the distinct normal output; do not resume gross-only
checkpoints as net results.

```powershell
python -m research.opportunity_first_replay --kind option --option-root C:/PremarketResearch/raw/OPRA.PILLAR/WP2H --option-decoder C:/Dev/midas_touch/research/learn_option_quotes.py --gross-only --output C:/Dev/midas_data/opportunity-first-options-gross
```

Use the existing reviewed decoder path as actually located in the preserved
local PR #103 checkout (not necessarily the example path). Run the prepared
CLI as an authorized independent local process with private logs. Before
running, check existing process/checkpoints to avoid duplicate writers.
The gross-only run performs price discovery and gross causal replay, not
a completed net-profit evaluation. Its `gross_only_replayed` records and
`gross_prediction`/`gross_shadow` labels distinguish it from the cost-backed
mode; do not feed gross-only outputs to the net daily audit.

Create private explicit cost assumptions for one modeled share or contract,
as appropriate; use the existing CostEstimate fields. Values below are
synthetic placeholders, **not current broker cost estimates**:

```json
{"version":"synthetic-only","quantity":1,"fees":"0.10","slippage":"0.00","allocated_operating":"0.00"}
```

Obtain dated stock eligibility rows containing the existing collector's fields
(`symbol`, `price`, `price_at`, `previous_close`, `previous_close_date`,
`public_float`, `public_float_asof`, source and availability clock for
each of price/previous_close/public_float). Store them locally as
`{"source":"verified scope description","by_date":{"YYYY-MM-DD":[...]}}`.
The existing eligibility gate evaluates them at 03:00 ET. Do not use later
prices or current float for past eligibility. This adapter ranks the supplied
verified cohort, up to 20; it does not assert that an incomplete universe is
market-wide. Preserve omitted, missing and unverified candidates separately.

```powershell
python -m research.opportunity_first_replay --kind stock --stock-db C:/Dev/midas_data/webull-evidence.sqlite3 --cohort C:/Dev/midas_data/stock-opportunity-cohort.json --costs C:/Dev/midas_data/stock-costs.json --output C:/Dev/midas_data/opportunity-first-stocks
```

Option history uses the existing same-day SPY CBBO-1m decoder in PR #103
(`research/learn_option_quotes.py`, existing Codex branch
`codex/decide-replay`). The explicit decoder path option accepts only the
verified PR #103 source hash; no unreviewed local code. Reuse existing
verified normalized caches when available. No lookup outside authorized local
archive, no unnecessary re-decode of normalized rows.

```powershell
python -m research.opportunity_first_replay --kind option --option-root C:/PremarketResearch/raw/OPRA.PILLAR/WP2H --option-decoder C:/Dev/midas_touch/research/learn_option_quotes.py --costs C:/Dev/midas_data/option-costs.json --output C:/Dev/midas_data/opportunity-first-options
```

Alternatively use `--input-dir` in place of the database/decoder options to
read one authorized normalized `YYYY-MM-DD.json` or `.json.gz` per day.
Format:
```json
{"date":"2026-12-21","kind":"stock","provenance":"synthetic","verified_dated_cohort":true,"paths":[{"instrument":"ABC","basis":"stock_close_proxy","rows":[{"at":"2026-12-21T08:01:00+00:00","close":"2.1","volume":"100"}]}]}
```

For options use basis `option_interval_quote`, exact same-day OSI SPY
instrument, right C/P, bid/ask and completed interval clock; do not substitute
SPY underlying candles. Preserve original source identification and exact
timestamps; avoid claiming a historical completed bar or interval quote
establishes actual receipt/fill. If source coverage is not verified, label it.

## What the program does

1. Read oldest session first. Replay minute observations with a frozen snapshot
   of the previous day's knowledge. Each earlier clue can schedule a later
   confirmation; if it appears, model the entry on the next contiguous observed
   minute; then watch for the exit clue or learned duration. Missing minutes or
   no-trade marks interrupt the sequence. Preserve failed confirmations,
   unresolved positions and modeled losses.
2. After the day's replay, map profitable trough-to-peak opportunities, including
   intermediate local windows and the largest window; inspect clues available
   before entry and before exit, including up to a 60-minute precursor. This
   is hindsight discovery only. Compare the stock cohort's pre-03:00 journey
   separately; do not treat it as a live pre-selection universe. Derive
   repeatable candidates and match earlier candidates on later days; all
   within-day outcomes update the state only after the full day's replay.
3. Record new, repeated or absent clues, concrete before/after knowledge
   changes, actual prediction timestamps, confirmation, modeled entry and exit,
   expected and observed gain/loss, and the watch criteria for the next day.
   Prior resolved shadow outcomes—not profitable hindsight samples—supply
   the initial empirical confidence. A first recurrence is two dates (also
   distinct stocks for stock rules) not an approved paper-release threshold.
4. Save a complete immutable per-date JSON record including next learning state
   atomically before progressing. On rerun, use the identical configuration and
   output directory. Completed dates are skipped; only new dates are read and
   processed. No unseen later day enters an earlier forecast. Missing intervening
   exchange dates stop the run instead of silently skipping; an explicit
   completed no-eligible-path date is allowed. Codex should run this deterministic
   program rather than manually inspecting every observation. An existing
   local scheduler can invoke it after completed data arrives only after
   separately approved operational integration; this increment creates no task.

The records keep dollar values in exact nanodollars and provide a plain-language
owner_summary with USD net for completed hypothetical episodes. Observations are
not actual paper fills or a feasible portfolio P&L (multiple instruments may
overlap; bank/risk controls belong to the existing execution path). Stock
close-price proxy is explicitly separate from option sampled bid/ask; quote age
and real fills remain unverified. This first pass does not incorporate news,
VWAP or every Webull feature; add dimensions when they are available and useful
to profit. The program has no order calls or runtime changes.

Report what was specifically learned, what changed, whether the forecast matched,
and modeled profit/loss only when costs are explicit. Gross-only reports keep
net unresolved and report gross separately. Keep code/test chatter and ordinary failed hypotheses
out of owner notifications. Publish permitted aggregate evidence and existing
artifact references in LEARN_PROGRESS.md after each day or bounded batch; no
source-restricted raw rows or derived figures without permission.
