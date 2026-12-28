# Pi — profit-oriented trade opportunity research

Owner direction December 23, 2026: research profitable buy/sell opportunities and evaluate the eventual authorized execution using actual Webull paper orders. One-minute collection and the current directional learning experiment remain inputs, not the trading objective. This increment is read-only, not paper operation authorization.

## Research interface

`midas_core.trade_opportunity.assess` accepts an independently verified exact same-day standard SPY option quote or admitted US stock/ETF quote, a bounded collection of verified chronological quote pairs, an explicit candidate holding horizon (supported horizons longer than one minute), broker-verified exit cutoff, versioned round-trip cost estimate, requested quantity and minimum evidence support. The authorized common read interface must supply actual quote event/receipt time, zero delay, positive bid/ask and displayed sizes in contracts for options or shares for stocks/ETFs, exact instrument identity and provenance. Do not infer timestamps or size units, substitute underlying prices, use midpoint as an execution price, or transfer evidence between exact contracts. The five-second freshness limit is reused from the existing order quote guard. The research interface does not independently authenticate the upstream source.

The initial conservative empirical comparison uses earlier quote pairs for the identical instrument, feed, provenance, session kind, elapsed horizon and entry bid/ask, with sufficient displayed entry and exit size. Both observations must have been available before the decision. Duplicate pairs count once and overlapping windows do not count as additional support. Conflicting identities are rejected. No retrospective order or fill is created. The proposed entry ask and exit target are a time-based research candidate, not guaranteed execution or an approved exit rule.

Net estimate for each eligible pair:

    (observed exit bid - observed entry ask) × quantity × verified multiplier
    - estimated round-trip fees - estimated additional slippage
    - explicit estimated operating allocation

The spread is already included in the bid/ask difference; do not subtract it again. Actual daily operating cost is reconciled and allocated once in Ben's existing financial reporting, not counted twice. Estimates are not actual fills, charges, or realized net profit.

The assessment returns a deterministic proposal ID, exact instrument, as-of quote evidence, sample pair IDs, quantity, entry ask limit, candidate exit time and verified cutoff, estimated break-even bid, empirical fraction of profitable observations, expected estimated net, average positive/negative net and worst observed net, purchase exposure and estimated full-purchase loss with costs (legacy premium fields remain for options). A positive sample mean is only a research screen. The sample fraction is descriptive, not a calibrated probability, and nonoverlap alone does not establish independence. No method is selected; no authority is granted. A target outside the cutoff, insufficient size/support or nonpositive mean returns explicit no-trade or insufficient-data status. Unknown costs are not assumed to be zero.

## Shared equity and option assessment (v2)

The same assessment and USD cost arithmetic serve admitted stocks, ETFs and same-day SPY options. EquityInstrument requires an independently verified listing/share-class identity and category; the ticker alone is not sufficient. Equities use a multiplier of one and whole-share quantities, options a verified standard multiplier of 100 and contract quantities. No training transfer across listings, instruments or asset types. Prior-session equity observations are eligible only within the same verified session kind; each quote pair stays within one verified session. The provider adapter must establish stable security identity and reconcile corporate actions, raw quote units and current authorized inventory before use.

Premarket and after-hours stock/ETF research requires an explicit provider-verified extended session policy from the existing equity calendar; no implicit extended session or overnight position assumption. Quote targets must precede the supplied verified exit cutoff. Qualifying low-float stock admission remains the existing collector/scanner responsibility (price strictly below $4, float at most one million, at least 20% increase from previous regular close); Pi does not invent eligibility. No equity order authority or extended-hours execution approval is granted by this research change. Existing option execution remains subject to its independent controls.

All assessments expose common instrument type, quantity unit, USD purchase exposure, estimated net profit and empirical profitable fraction. These can be compared as research evidence with support, exposure, horizon and uncertainty visible; they are not an automatic selection or risk-approved order. Stock/ETF sides are buy/sell; options buy-to-open/sell-to-close. No shorts, margin, exercises or broker access added.

## Read-only collector bridge

`midas_core.trade_opportunity_bridge.evaluate` reads the existing indexed
`captures` journal as documented by the independent collector. It queries one
authorized category and instrument, snapshot rows only, bounded by actual
receipt time (maximum seven days and 10,000 rows). It refuses an absent or
unexpected market cursor index instead of scanning the whole collector.
There are no provider calls, source writes, duplicate market archives, account
reads, scheduled tasks or runtime changes.

The trusted caller must provide a separately verified SnapshotScope: exact
instrument and provider instrument ID; evidence reference for inventory
admission, listing/contract identity, continuous identity and price basis,
USD and size units, timestamp and session semantics; earliest valid interval;
and actual scope verification time. A scope object is not itself independent
verification. The adapter checks the collector feed, symbol, canonical
receipt, epoch-millisecond quote timestamp, explicit zero delay, positive
two-sided prices and whole displayed sizes. Options additionally require
matching discovery metadata including multiplier, right, strike, expiration,
underlying and provider instrument ID. Equities require matching provider
instrument ID and separately verified stable listing identity. Contradictory
currency fields are rejected; absent currency is eligible only if the
independent source verification establishes USD. The initial scope is strict;
older snapshots without the metadata, unknown delay or unverified session
labels remain gaps, not estimates.

Identical repeated quote events contribute only once; conflicting events are
excluded and counted, without modifying the original journal. No fallback
from an invalid latest capture to an older quote. Exact elapsed-horizon
pairs must remain in the same verified session; no timestamp rounding,
nearest-quote substitution or assumed liquidity. At issuance the reference
must still be fresh using the real clock; injected clocks produce synthetic
results only. No proposal is created from a stale historical quote.
The adapter returns explicit coverage/rejection counts and an assessment
when eligible, with source lineage and the existing no-order flag.
A seven-day bound and strict matching are initial engineering limits,
not chosen profitable trading rules.

Actual Windows deployment, independent verification of the Webull snapshot
semantics and inventory scope, and inspection of the stored local fields
remain required. In particular the collector documentation records unknown
snapshot delay, missing fields and incomplete rotation coverage; collecting
a snapshot alone does not establish executable quotes or sufficient pairs.
No actual opportunity, forward profitability or paper trade is claimed.
The bridge consumes the existing collector schema without altering Codex's
pending collection work. Durable prospective proposal/outcome persistence
and independent validation are separate remaining work.

## Pattern-led entrance and exit discovery — owner direction December 24

The fixed-horizon quote comparison above remains a research comparator, not
the strategy objective. The owner's actual local audit found 3,033 unique
option quote events with reported zero delay, receipt age at most five
seconds and positive prices/sizes among 12,000 sampled snapshots, but no
exact 5/15/30/60-minute pairs. Sparse contract coverage and irregular event
timestamps must be measured, not concealed by timestamp rounding.

`midas_core.trade_pattern_research` reuses the same verified quote identities,
receipt clocks, liquidity and explicit round-trip USD cost model. It tests
observed movement sequences for **both** entry and exit, not a predetermined
holding duration. The initial symmetric directional_grid contains every
combination of one- and two-move up/down entry and exit sequences. This
bounded grid is an exploratory design choice, not a discovered or approved
production rule. U requires bid and ask both rising, D both falling; F
indicates unchanged prices and X mixed side changes. Longer or F/X patterns,
volume, magnitude/acceleration, spread, independently verified imbalance,
news and other context remain separately evaluated hypotheses; a quote-size
change is not evidence of buyer/seller intent.

The historical researcher supplies an authorized development-only window in
one verified instrument/session, verified exit cutoff, explicit quantity and
cost estimates and a bounded observation-gap limit. Pi recognizes entry
using only successive observed states known by receipt time, then exits at
the first subsequent matching exit sequence. Entry is valued at the observed
ask, exit at observed bid. A missing quote or excessive gap while open, an
insufficient displayed exit size at the first signal, or the window ending
without an exit produces an unresolved outcome. Do not assume the position
closed or continue opening new positions after an unresolved outcome. No
forced close, hindsight extrema, fabricated quote, overnight transfer or
fixed holding period. Actual order execution would require separate
independent risk/expiry/close controls; quote prices are not guaranteed fills.

The result preserves the actual observation identities and event/receipt
times, estimated after-cost closed outcomes, completed versus unresolved
episodes, empirical profitable fraction, expectancy, observed adverse
closed outcomes and measured holding durations. If any episode is unresolved,
complete-sample profit fraction and expectancy are suppressed; closed-only
statistics are clearly labeled. Nonoverlap within each candidate does not
establish independence; comparisons across candidates use overlapping data
and cannot be added. No strategy is automatically selected or deployed.

`research_captured` uses the same read-only snapshot loader, with a separate
historical receipt cutoff, so later captures cannot change the earlier
development window. Known conflicting events prevent inference in that
window. No collector edits, market API requests, duplicated archive, historical
forecast issuance or orders. Independently verified local source scope,
identity, quote units, admission, session coverage and costs remain necessary.

Next evidence task: measure observation continuity and actual support on
authorized local data, run the bounded candidate grid, and freeze promising
entry/exit rules and comparison windows **before** independent chronological
evaluation. Report incomplete/censored paths and sample uncertainty;
do not open reserved evaluation data for discovery. Ben must learn from
prospective outcomes and subsequently reconcile actual Webull paper fills
and costs. Positive development results alone do not justify selecting a
strategy or activating paper execution. No claim of discovered profitability
or independently validated pattern is made by this implementation.

## Conditional probability of profitable entry/exit combinations

Owner clarification December 24: the object of learning is the conditional
probability of a profitable complete entry-and-exit pattern combination,
not simply the probability that the next price rises. For an observed open
research episode, separately estimate the net value of exiting at the current
bid versus continuing to the first subsequent specified exit pattern.

`midas_core.pattern_profit_learning.PatternProfitLearning` extends the
existing ProspectiveLedger database, monotonic clock and outcome
classification; it does not introduce another raw archive or directional
learner. It requires the same independently verified exact instrument, feed,
session, actual quote event/receipt times, quote sides and sizes, explicit
cost model and exit cutoff. A caller must provide ordered, complete eligible
observations; this module cannot infer missed observations from silence.

A frozen profile includes both entry and exit patterns, exact instrument and
feed, session kind, cost/quantity and continuity/cutoff policy, bounded
session window, versioned market feature labels and the stage (entry or
hold). Optional Conditions records require a quote-aligned availability
clock and auditable feature evidence identifiers. Feature classifications
and their completeness must be verified by the authorized adapter. The
initial implementation learns only within exact instruments; independent
evidence is required before pooling contracts or security identities.

At a fresh observed entry, Pi freezes the existing support, estimated
profit/loss/flat probabilities and expected net result from prior mature
outcomes. Insufficient support produces an abstaining estimate, but the
research episode is recorded and graded even when no order is placed.
At a fresh continuation quote, Pi can freeze a separate conditional hold
forecast including observed exit-pattern progress and the sign of the
current modeled exit-now net. Its outcome is both the eventual complete
trade net and the incremental modeled net versus that quote's immediate
bid exit. No fixed holding period or retrospective selection of the best
price. The same candidate cannot overlap another open episode of that
instrument/session, and at most one checkpoint per episode and conditional
profile enters the sample. Repeated conditions return the original
checkpoint, not a new independent sample. Changed observed conditions can
create bounded new checkpoints; continuous runtime refresh remains to be
integrated.

When independently verified news coverage is supplied, use the existing
Cronkite ingested news observation/version identities and actual
availability, including known relevant versions in the covered interval.
Unknown news coverage yields only the market profile; it is never treated
as covered-no-event. Covered event/no-event profiles and a simultaneously
frozen matched-market baseline are separate from the all-market baseline.
Duplicate story versions contribute once to context. Market-plus-news
conditional estimates are not arbitrary probability multipliers; matching
and incremental value still require independent evaluation.

Ben consumes the first eligible subsequent exit signal using observed bid
and entry ask after costs. A gap, insufficient displayed exit size, or
verified expiry without an exit is explicitly unresolved, not a flat or
losing trade invented from missing data. Grade the original frozen estimate
and update support for future forecasts, including negative outcomes and
abstentions. Keep expected complete-trade profit separate from expected
incremental benefit of holding. An unresolved terminal sample suppresses
the full empirical probability/expectancy; pending and closed-only counts
remain visible. Frozen probability scores and hold-improvement scores are
diagnostics, not proof of calibration or optimal exit. Retention uses the
existing six-calendar-month cutoff; deployment must invoke the pruning
method and verify storage/backup retention.

No rule is selected, no actual fill is recorded, and no order is authorized.
Synthetic verification demonstrates the durable feedback arithmetic and
distinct hold-versus-exit comparison only. Actual Windows quote consumer,
all-data disposition, verified feature derivation/news coverage, stable
cohort definition and independent chronological evaluation remain RED.
Exact same-day contract support may remain sparse; do not fabricate support
or use reserved outcomes. Ben/Jimmy reporting integration and reconciliation
of actual paper fills remain separate acceptance work.

## Connected prospective learning cycle

`midas_core.pattern_learning_cycle.PatternLearningCycle` connects the
existing collector's indexed snapshot captures to the integrated
PatternProfitLearning implementation in the existing ProspectiveLedger.
It is a bounded tick interface for the existing continuous observation
service, not a new collector, scheduled task or trading runtime.

The deployment owner supplies one independently verified SnapshotScope,
session kind/start, verified exit cutoff, explicit candidate pattern list,
quantity and costs, observation continuity bound, learning window and minimum
support. Configuration is immutable for that instrument/session stream.
No defaults select a production strategy. The caller schedules ticks only
for authorized development/forward research scopes. The cycle reads the
collector in read-only SQLite mode with its market cursor index and requires
append-only unique receipt keys committed in receipt order. This upstream
assumption, data-source identity and actual units must be confirmed locally.

Each bounded tick consumes the next stored receipts, normalizes them using
the existing quote verifier, and records a durable evidence disposition in
the same ledger transaction as the receipt cursor, pattern history,
forecasts and grades. It grades earlier open research episodes using
successive eligible quotes, then issues entry forecasts for matching
candidate patterns and hold checkpoints for still-open episodes only at the
fresh final eligible capture, with no backlog beyond the batch. Catch-up,
stale quotes, missing patterns and insufficient size do not create
retrospective forecasts. Repeated events cannot multiply samples; conflicting,
out-of-order or ineligible captures interrupt affected research paths as
unresolved, not as presumed closed trades. Later eligible observations
continue through the stream. A session ending with an open path is recorded
as unresolved without claiming verified coverage. A failed transaction
cannot advance the cursor past uncommitted learning or grading.

Market feature context can be supplied by the independently verified
Conditions callback. News context is consumed from the existing ingested
Cronkite `news_observations` table using a trusted, bounded read-only
coverage callback for each decision interval. When coverage is verified,
canonical relevant story-version IDs are derived from the existing evidence
and a matched market baseline and news-conditioned forecast are frozen
together. When coverage is unknown, the market path still runs and the gap
is recorded. No absence of stories is treated as a verified no-event
interval. Adapter failures roll back the batch for explicit recovery;
do not substitute guessed coverage or weights. No duplicate news poller
or news archive. Existing Cronkite ingestion remains responsible for
all-story dispositions.

The cycle retains per-capture disposition, forecast status and outcome
references, including no-entry observations, and reuses the six-calendar-month
prune operation for its own derived state and pattern evidence. The local
service must schedule pruning, supply real verified scopes and context,
maintain source-health and single-consumer ownership, and report coverage
and failures through existing Ben/Jimmy and immediate critical alerts.
Unknown/unadmitted instruments and other market/news fields must continue
through their existing learning paths; this scoped snapshot cycle does not
claim all-data acceptance.

Synthetic end-to-end verification covers actual SQLite schema reads,
entry/hold/exit feedback, restart, no backfilled issuance, rejection and
conflict dispositions, canonical news versions, atomic rollback and
retention. Actual Windows scheduling/deployment, verified source coverage,
feature derivation, real prospective outcomes and independent performance
validation remain separate. No order authorization or spending.

## Existing continuous service deployment (opt-in)

The existing `market_learning_bridge` command accepts an optional
`--pattern-config <local manifest path>`. It calls PatternLearningService
in the same process and existing prospective ledger, after the existing
Cronkite ingestion step and before the equity-bar learning tick. The
default command remains unchanged. This is an observation-only integration;
do not launch a second learner or modify the collector.

The local JSON manifest must have version `pattern-learning-service.v1`,
mode `observation_only`, and a nonempty `plans` list (maximum 16 explicit
instrument/session plans per initial bounded deployment). Each plan requires:

- instrument (US_STOCK/US_ETF category, symbol and verified security_id; or
  US_OPTION category, exact symbol, underlying, expiration, strike, right and
  multiplier);
- provider_instrument_id, valid_from, verified_at, verification_id, size_unit;
- session_kind, start, exit_cutoff and optional verified session_policy;
- patterns (explicit objects with entry and exit strings);
- costs (version, quantity, fees, slippage, allocated_operating);
- max_gap_seconds, window_sessions and min_support.

All timestamp values must be timezone-aware. Do not turn example/test
identities, costs, gaps or candidate choices into verified production inputs.
Only admit actual independently verified scopes, with an auditable reference
to identity, units, source and admission evidence. The manifest is frozen
during a process; changing or omitting unfinished session plans on restart
requires reconciliation. Future plans wait for their verified start and
availability. Completed historical scopes can grade preserved forecasts but
cannot create historical ones. Same-day option scopes do not roll forward
automatically to new contracts.

The service invokes the connected cycle with bounded batches and daily
pruning. The CLI does not implicitly install verified news-coverage or market
feature callbacks: existing news ingestion continues, while the pattern
path reports unknown news coverage and learns quote-pattern-only until the
authorized adapter is available. This is not a verified no-news interval.
Full market/news feature learning, sustained fresh-tail throughput and
supervised status reporting remain acceptance requirements.

Deployment owner must preserve local changes and existing schedules, confirm
source/ledger paths and service ownership, reconcile the current local
collector worktree, integrate the opt-in flag in the existing supervisor,
supply verified session manifests, and validate real prospective feedback
and retention. No additional process, subscription or orders. Synthetic CLI
and service regression is not evidence of deployment on the owner's PC.

## Integration and evidence still required

- Obtain verified exact instrument quote-pair history from the authorized local common data interface, including current and historical displayed size units, provider event/receipt time, delay and session coverage. Strict same-instrument and same-entry-price matching may be sparse, particularly for 0DTE; report insufficient support, do not invent it. The exact elapsed horizon is not a rounded minute endpoint or arbitrary substituted observation.
- Freeze candidate criteria and sample boundaries, persist proposals with the existing observation/evaluation lineage and grade independently against subsequent quotes; assess coverage, sensitivity, calibration, out-of-sample and stress performance. Any pooling across instruments or broader feature matching requires an explicitly evaluated and approved method.
- Connect research output through Joe's existing trusted decision/risk/clerical path only after verification and owner-approved strategy/supervised paper release. Do not pass this dictionary directly to an order executor. Joe must independently verify account, remaining risk, fresh executable quote, approved position sizing, expiry/close policy and all safety gates. The daily loss limit and $10 daily true-net objective are not permission to trade or guaranteed stop-loss execution.
- Ben must reconcile actual Webull paper fills and expenses using existing order and accounting journals. Report no-trade and rejected opportunities, modeled quote outcomes separately from broker-simulated paper fills, and no live-trading claims. No new broker requests or storage system introduced by this module.

Synthetic regression verifies stock/ETF share sizing, comparable USD estimates, listing isolation, verified extended-session handling, cost math, no profitable label from direction alone, exact identity and provenance, freshness, no future evidence, support and size, nonoverlap and cutoff. Actual deployment, predictive performance and execution readiness remain RED.


## Minimum initial decision policies — proposed December 27, 2026

Owner direction: Decide → Trade → Learn; cover 0DTE SPY, FMP-style stock trades and short-term multi-day stock positions. The first rule must be measurable and learnable, not perfected. The following **experimental baseline proposals require owner approval**. No rule has demonstrated profitability or is authorized for execution.

Reuse the existing `Pattern("DU","D")` entry/exit research and feedback interface for intraday research. It already has synthetic regression coverage. D means both bid and ask decline; U means both increase. Unchanged/mixed movements are not D or U. Use sequential verified observations of one instrument, with the existing explicit gap bound and a predeclared observation cadence appropriate to the strategy (not an assumed one-minute decision interval). Do not round or substitute observations, backfill decisions or infer a probability from price direction. The recorded local audit contains no exact horizon pairs and does not establish relative pattern performance. Therefore DU/D is a reproducible initial baseline, not a data-ranked winner. Where eligible prior outcomes exist, report their net estimates and uncertainty using the existing learner; keep unavailable expectancy/probability null. Compare alternative patterns later using actual outcomes rather than optimizing before the first experiment.

| Trade type | Entry hypothesis | Hold/exit hypothesis |
|---|---|---|
| 0DTE SPY | A verified same-day standard SPY option shows D followed by U. Evaluate admissible calls and puts separately; choose one eligible contract using the best supported expected net result when comparable, otherwise explicitly retain unknown ranking and abstain from an unsupported choice. | Hold pending the first subsequent D; propose exit at that signal or earlier mandatory risk/verified closing cutoff. No option overnight or exercise. |
| FMP style | Current scanner admission: price strictly below $4, public float at most 1,000,000 shares, gain at least 20% from the verified prior regular close. For an admitted stock, require D followed by U. Scanner eligibility alone is not a buy signal. | Hold pending first subsequent D; propose exit at that signal or required session/risk cutoff. No unauthorized overnight holding. |
| Short-term buy and hold | Use the same D/U hypothesis on consecutive completed regular-session daily closes of one verified stock listing, with corporate actions reconciled and point-in-time availability verified. This is a proposed daily-close baseline, not a claim that the intraday learner already supports cross-session episodes. | Review every existing stock position regardless of acquisition source at each completed daily close and when existing safety controls require review. A lower close than the preceding verified close produces a candidate sell decision; otherwise continued holding remains a candidate only when authorized. Reassess available evidence rather than assume price recovery. Missing evidence is a review exception, not an automatic sale or permission to hold. |

Sizing proposal: start with the smallest whole tradable unit (one standard contract or one share) for a new experiment if eligible and sufficient to produce measurable net results after explicit costs. Abstain if it cannot fit remaining approved risk, available bank, displayed liquidity or verified session constraints. Existing holdings are evaluated against their actual available quantity and cost basis; no invented sale quantity or maximum loss threshold. A subsequent owner-approved rule may size differently. A daily-close signal is only known after the close; evaluate at the next verified executable session, never pretend the prior close was an available fill.

For each type, the next implementation step is one timestamped read-only decision using verified instrument identity, available market evidence, quantity, expected net/probability when supported, reason, exit rule and policy version. Use current research and position evidence; preserve all existing risk, data eligibility, account, supervision and owner release gates. Cross-session holdings need a distinct validated evidence path; the existing same-session pattern module does not certify it. Existing stock-holding permissions and individual-stock maximum loss remain separate unresolved policy questions. Do not add new data subscriptions, duplicate ledgers or services, execute paper orders, or authorize live trading. The user has not yet approved these proposed baselines.


### Initial read-only decision interface

`midas_core.initial_decisions.decide` implements the proposed initial rule for `spy_0dte`, `fmp` and `buy_hold`, reusing verified quotes, the DU/D pattern and completed-close Observation records. Supply actual decision time, independently verified instrument scope, explicit paper inventory (including verified flat status), approved remaining entry budget and one-unit costs. Supply a verified intraday exit cutoff and observation gap bound; for new FMP entries supply current eligibility evidence tied to the current quote. Multi-day decisions use consecutive completed regular-session closes through the preceding exchange session, with independent daily source/identity/corporate-action verification. Overnight authorization is supplied by the trusted caller, never inferred from the strategy name. Existing holdings can produce a sell candidate even without admission for new entries. Missing data or an unavailable exit is an explicit review exception, not permission to hold.

One-unit buys require the proposed down-up signal and fit within the supplied budget. A matching existing frozen entry forecast may provide exploratory net expectancy and profit frequency; nonpositive known expectancy blocks entry. `choose_entry` selects a sole eligible baseline candidate or a uniquely highest comparable frozen expected net among eligible candidates; otherwise it abstains. This does not establish a calibrated probability, verified universe completeness or independent strategy approval. Held positions must be reviewed independently, not ranked away. Daily-close signals use the next session's executable quote, not an assumed fill at the prior close.

The decision record contains a deterministic ID, timestamp, provenance, instrument, quantity, reason, evidence lineage and available entry/exit references. It is deliberately nonexecutable (`order_authorized=False`, `actual_fills=False`). The trusted caller must verify evidence authenticity, ongoing position review, pending orders, actual risk and cost budgets, and ownership of approved policies; no new risk rules or authorization are introduced. A missed decision tick, absent quote, failed sell or cutoff after the supported market closes still requires existing protective escalation. This is a per-observation decision function, not a scheduler, persistent decision journal, or new trade runtime. Actual local candidate evaluation, daily evidence adapter, durable decision/outcome linkage and independent execution release remain outstanding. Synthetic tests do not establish actual profitability or deployment.


## First-run observed candle discovery

`midas_core.observed_pattern_discovery` reuses the existing probability replay JSON (authorized historical development sessions, exact market identity and completed minute closes). It enumerates observed overlapping suffixes of explicitly configured lengths (up to 16 movements), supports sampling strides, exact in-session elapsed outcomes, calendar weekday/hour and movement-magnitude conditions and combinations, and exact elapsed-minute Pearson correlations of contiguous one-minute returns. Cross-session lag pairs are separate; gaps never create price movement or fill missing endpoints. The report contains sample support, distinct sessions, conservative nonoverlapping window counts, missing outcomes, conditional up/down/flat frequencies, average return/magnitude and descriptive edge against the pooled same-horizon baseline. Ranking is exploratory, not a test of significance or proof of an executable trade.

Run locally against an already authorized development replay input (not a reserved split); example PowerShell command from the repo with its configured Python environment:

```powershell
python -m midas_core.observed_pattern_discovery <existing-development-replay.json> --lengths 1 2 3 4 5 6 7 8 9 10 12 --horizons 3 5 10 15 20 30 60 --lags (1..390 + 1440 + 1620 + 2880 + 10080) --min-occurrences 10 --min-sessions 3 --top 30
```

Replace the input placeholder with an actual verified local path. The example search/support values are research choices, not approved production or statistical-validation thresholds; adjust declared dimensions and use separate runs if the work bound is exceeded. Repeat with compatible horizons for other strides. Output only permissible derived summaries; retain licensed inputs locally. Do not claim this close-only research is executable net profit: it does not calculate historical bid/ask fills or option premiums. Use existing exact-quote profit research for subsequent candidate comparison. Independent chronological validation, wider periodicity and spectral searches, actual volume/news features, verified cross-session stock decision outcomes, and selected entry/exit rules are still required. No new data collection, runtime or orders.


## Observed quote-pattern profitability discovery

`midas_core.quote_profit_discovery.discover` counts every observed two-sided quote movement suffix of the requested supported lengths (1–4, including U/D/F/X) within one exact verified instrument/session window. It tests all entry/exit pairs surviving the explicitly declared occurrence screen, in bounded batches using the existing causal `trade_pattern_research.research` implementation. No fixed holding time, future-best exit, underlying-price proxy, cross-contract pooling or arbitrarily favored pattern. A work-bound rejection is explicit; narrower declared searches may be run separately. Occurrence support is not the same as completed trade support.

The output ranks complete supported samples by total modeled net on the identical window/cost/quantity basis, then closed-trade drawdown and completed trades. It also includes average net, profitable fraction, worst/best trade, holding-duration distribution, maximum modeled purchase exposure plus costs, and a reproducible episode evidence digest. Unresolved exits are reported separately and never ranked as complete. Closed-trade drawdown omits unrealized/intratrade drawdown; quoted displayed liquidity is not a fill guarantee. Results describe observed sampled quotes, not full market coverage or an approved strategy. Multiple testing and sample dependence require later frozen chronological evaluation. The model deducts explicit fees, slippage and allocated operating costs; actual daily expenses must still be reconciled once.

The local CLI reuses existing independently verified development-only snapshot scopes and their cost/cutoff/gap settings from the observation manifest format. The manifest's preselected patterns are ignored during discovery. Example, after resolving actual local paths and approved evidence:

```powershell
python -m midas_core.quote_profit_discovery <collector.sqlite3> <verified-development-manifest.json> --lengths 1 2 3 --min-occurrences 5 --min-completed 3 --top 25
```

These support/search values are illustrative, not new release thresholds. The underlying existing indexed reader is limited to recent bounded windows (seven-day lookback, 10,000 captured rows per window); scope verification, authorized dates, actual receipt/identity/units/coverage and explicit cost estimates must be supplied locally. Invalid/conflicting captures produce a coverage review result rather than a full-window ranking. CLI returns one derived summary per verified scope, without raw quote rows, and performs no broker requests, database writes, scheduling or orders. Older Databento options require an independently verified compatible adapter; multi-day stock entry/hold/exit research requires separate cross-session identity and holdings evidence. No actual rule selection or local run is claimed by this increment.


## Decide: shared evidence-based action comparison

`midas_core.initial_decisions.decide` is the default observation-only decision function for SPY 0DTE, FMP and stock holdings. The former DU/D baseline is now explicitly named `compare_fixed_pattern` and is an inactive research comparator only. A missing selected rule or supported forecast never activates it.

Use an independently verified historical rule reference frozen before the current observation, and the current frozen Pi/Ben forecast for the corresponding instrument, stage, cost/quantity, feature and news-comparison profile. A verified caller supplies the relevant predeclared context profile; do not retrospectively select the best forecast among multiple contexts. Exact quote, time, instrument, profile, support, coverage and cost compatibility are checked. For entry, compare expected net against zero and the independently supplied remaining funds/risk budget; use only the quantity supported by that forecast, not extrapolated per-share or per-contract performance. Existing FMP eligibility is required for new buys. For holds, compare expected additional net against immediate liquidation (zero additional return), and require the forecast's conditioning state to be independently matched to the reconciled holding. Sell if expected incremental net is nonpositive; positive incremental net supports holding. Unknown or incompatible evidence calls for explicit review, not permission to hold. Mandatory closing cutoffs and specific overnight authorizations remain independent constraints. No risk-limit or order authority changes.

The existing learning service currently produces same-session conditional pattern forecasts; news-conditioned variants are supported at the decision interface, but independently triggered news-only/rumor predictions, verified live feature/context routing, actual holding-state linkage, cross-session forecasts and comprehensive candidate/size evaluation remain unfinished. No new forecast, historical rule, account observation, or local deployment is implied by synthetic tests. No trading activation.


### Connect Decide to the existing observation cycle

The existing `PatternLearningService.tick(decision_context=...)` passes an optional read-only verified-context callback into the existing `PatternLearningCycle`. The callback takes the fresh `VerifiedQuote` and actual decision clock and returns the trade type, independently reconciled position and previously frozen selected rule (or explicit unknowns), plus applicable entry budget, FMP admission and stock overnight authorization references. It must not supply forecasts or perform orders, provider requests or ledger writes.

Only actual current forecasts emitted by the existing Pi/Ben cycle are eligible. Joe matches the selected profile and exact current reference; he does not pick whichever context predicts the highest profit. Missing/ambiguous forecasts are recorded without a speculative fallback. Mandatory exits remain evaluated at a fresh verified quote even without a forecast. Catch-up never generates a retrospective decision. Decision and forecast lineage commit with the existing capture disposition and learner cursor; the existing retention path applies. With no callback, observation behavior is unchanged.

This is an opt-in code connection, not local deployment. The Windows supervisor/CLI still needs the independently verified live context adapter, selected rule, actual inventory/risk inputs, and verified news/feature coverage wiring. The current session pattern learner cannot generate independent news-only triggers or cross-session forecasts. No trading permission or change to the suspended runtime.


### Verified account and rule context for Decide

`midas_core.verified_decision_context.VerifiedDecisionContext(account=..., read_snapshot=..., read_evidence=..., warren=...)` implements the existing `PatternLearningService.tick(decision_context=...)` callback. The locally verified evidence producer acquires the complete reconciled account snapshot outside the learning transaction through the existing account reader. The adapter retrieves that immutable snapshot by ID only, independently checks fresh paper-mode and snapshot-bound evidence, and maps the exact reconciled holding quantity (including available-to-close shares/contracts). The existing account snapshot hash is the position review ID. A missing or unsupported holding mapping is never interpreted as a flat account.

The trusted local `read_evidence(reference, now)` supplies the trade type, snapshot ID, paper-mode proof and selected frozen rule, plus independently verified USD funds, FMP admission, holding-profile match and any specific overnight authorization when applicable. Snapshot-bound proofs carry account, snapshot ID, evidence ID, verified flag and actual observation time; holding proof additionally identifies the exact current quote, instrument, quantity and selected profile. Account IDs stay out of the returned audit summary. For a new entry, the exact forecast quantity and cost model are evaluated against independently verified spendable funds and existing Warren `assess` (and its configured anomaly suspension). Equity is not cash; no new risk formula or threshold. A zero budget rejects only that candidate; an unknown budget does not invent a quantity. Forecast costs below the verified fee amount are incompatible. Holding/exit reviews do not require new-entry funds. Existing Joe checks, independent execution approval, and all safety controls remain unchanged. Context evidence is recorded alongside the existing observation-only decision, not as permission to trade.

The current main-branch `AccountSnapshotReader` verifies option holdings but cannot independently reconcile stocks or expose spendable USD funds. Its shared account/risk files are also in unfinished PR #29; they were not edited by this increment. Before local operation, verify actual account mode, cash field semantics, complete stock listing/lot mapping and current read-only snapshot producer, then connect the selected real rule and verified contextual evidence to the existing service. A trusted stock-capable snapshot must include exact `instrument_identity` on stock holdings. No inferred cash, stock ownership, fixed rule, holding authorization or synthetic evidence may substitute for that verification. The code connection is tested; Windows deployment, actual holdings/funds verification, full holdings enumeration, real rule selection and paper authorization remain separate.


## Stock discovery: event-driven and multi-session comparisons

`midas_core.multiday_stock_discovery` extends the same exploratory quote-profit mathematics to stocks that may be held across sessions. It does not create a decision engine, a scheduler, or an overnight holding permission. Two local research dimensions are available:

- `discover_events`: examine every eligible fresh quote/context observation, discover observed quote-movement suffixes (lengths 1–12) and independently verified point-in-time `Conditions` labels, and compare single conditions and observed two-label combinations as entry/exit candidates. A condition may be a market pattern, daily state, news or rumor classification, or a combination. The first matching subsequent exit uses the observed bid; duration is measured, never prescribed. Each modeled holding records a hold-versus-sell comparison at the first eligible observation of each condition in that episode, using the eventual rule exit bid versus the then-current bid and deducting incremental carry. Purchase costs and round-trip costs are deducted once from entry-to-exit results. Missing feature coverage is unknown rather than a no-event label; a gap while held, unknown exit condition, insufficient exit liquidity, or unclosed position is unresolved. Incomplete candidates are separated from complete-sample rankings. Regular-session quote sequences reset across sessions; cross-session holdings require consecutive verified exchange sessions with sampled edges within the explicit continuity gap. Same-session missing quote gaps are reported even while flat.
- `discover`: a daily-close comparator uses completed, actually available consecutive session closes and the first eligible quote in a declared next-session sampling window. This is only one historical research dimension; it is **not** a waiting period, scheduled production review, or rule requiring daily price confirmation.

Both reuse the existing `VerifiedQuote`, `CostEstimate`, Pi/Ben distribution and Conditions semantics, with the same expected net and incremental net concepts consumed by Joe. They output observed support, net profitability, closed-trade drawdown, missing paths and evidence digests without raw quote records. Candidate ranking is exploratory; overlapping conditional checkpoints are not independent observations. No actual fills, calibrated probabilities, live forecasts or selected production rule are implied.

Run against a locally verified development-only JSON export:

```powershell
python -m midas_core.multiday_stock_discovery <verified-stock-development-export.json>
```

Common fields: `instrument` (EquityInstrument metadata), `scope_id`, `provenance` (historical_development), `as_of`, `costs` (CostEstimate constructor fields), `quotes` (feed, evidence_id, event_at, available_at, bid, ask, bid_size, ask_size, delay_minutes), and `search`. Event mode sets `research_dimension` to event_conditional_stock, includes aligned `contexts` (null for unavailable, otherwise version, labels, evidence_ids, reference_id, available_at), and declares carry_per_session, lengths, max_gap_seconds, feature_version, feature_names, combination_order, min_occurrences, min_completed, top and optional max_work. Daily mode sets daily_pattern_comparator (default), includes daily_feed, daily_price_basis, closes (session, event_at, available_at, price, observation_id), and declares carry_per_session, lengths, decision_offset_minutes, quote_window_seconds, min_occurrences, min_completed, top and optional max_work. Search parameters and explicit carry estimates are research settings, not approved risk limits. Reuse existing authorized local exports/adapters; do not manufacture missing stock quotes, corporate-action continuity, contextual news/rumor labels or costs.

Actual multi-day source coverage, point-in-time feature derivation, selected rules, chronological forward evaluation, continuous cross-session prospective learning and actual stock ownership/cost linkage remain to be verified. No additional spending, overnight authorization, order execution or runtime deployment.


### Independent news and rumor entry triggers

The existing observation manifest's `patterns` cohort can include a `ContextTrigger` definition instead of a movement-only entry/exit pair. Example research candidate (illustrative, not a selected rule):

```json
{"feature_version":"verified-context.v1","labels":{"rumor":"positive"},"lookback_seconds":120,"exit":"D"}
```

A context candidate requires an independently verified, fresh `Conditions` record matching its declared labels, and matching coverage of relevant canonical versions in the existing Cronkite news journal within the explicit lookback. Missing coverage or classification never becomes an assumed event. The first eligible fresh quote can issue the experiment, even with no preceding price movement. The selected exit sequence is the experimental outcome definition; entry does not depend on it. Same event versions cannot create repeated samples for the same candidate in the same instrument/session. The trigger definition remains part of the frozen forecast profile. The existing episode, net-return distribution, hold checkpoint, grading and Joe routing are reused; market-only comparison labels on such an episode refer to the already event-selected cohort, not an unconditional no-news baseline.

This increment connects independent contextual entry forecasting and the existing conditional holding review at fresh quote observations. The existing session cutoff and risk/authorization controls are unchanged. It does **not** install a news or rumor classifier, verify live source coverage, wake on a news-only update without a fresh quote, implement contextual terminal exit conditions in the prospective ledger, or support cross-session prospective episodes. A contextual hold forecast may support selling through Joe's existing incremental-profit comparison; no direct automatic rumor order. Actual source/classification callbacks, selected historical rules, local runtime connection and forward validation remain pending.


### Independent contextual terminal exits

A research candidate may retain its price-sequence or contextual entry and
declare a contextual exit instead of a price exit. The existing manifest
accepts an exit object with `feature_version`, `labels` and
`lookback_seconds` (for example, a verified negative-rumor classification).
The rule is frozen before the observation; neither classification nor
price movement alone establishes its profitability.

The same prospective episode ledger tests the first matching exit on a
fresh quote, records the canonical news coverage and feature evidence, and
grades modeled net and incremental hold outcomes. Missing or late context
makes the path unresolved rather than silently skipping a possible exit.
Catch-up evaluation is limited to evidence available at receipt. Existing
price-only rules remain unchanged.

Joe also reviews a selected contextual terminal rule against independently
verified actual holdings, even without an open modeled episode. A current
matched exit can record an observation-only SELL recommendation without
requiring a price reversal or inventing a new profit forecast. Rule lineage,
holding profile, quantity, cost model, session window and fresh contextual
evidence must match; unknown evidence requests review. Existing cutoff,
account and order-authorization protections remain intact.

This is code-level integration, not a selected trading rule or operational
deployment. Real classification/coverage adapters, historical rule selection,
live account inputs, news-only wakeup without a fresh quote and cross-session
prospective learning remain separate unresolved dependencies.


### Cronkite journal to Pi/Ben contextual triggers

The existing `market_learning_bridge` opt-in pattern service accepts
`--cronkite-context-config` pointing to the actual independently verified
Cronkite source configuration already used by its collector, together with
`--verified-news-journal` and `--pattern-config`. It uses the existing
`NewsEvidence.ingest` cursor before invoking the existing entry/hold/exit
callbacks; no new collector, scheduler, agent or paid source is introduced.

The `cronkite-credibility.v1` Conditions profile uses source-attributed
credibility categories, not forecast polarity: news = official, reported or
independently corroborated; rumor/claim = unverified, disputed or debunked.
These labels describe attribution and claim state, not independent proof or
an assertion that every unverified item is a rumor. A newer canonical
version supersedes the earlier state of the same story without deleting its
evidence. Distinct current states are mixed; an eligible group absent in the
recorded cohort is none. Source-health and recorded-scope labels distinguish
different coverage states and configured source inventories. Example
illustrative candidate: `{"feature_version":"cronkite-credibility.v1","labels":{"rumor":"unverified"},"lookback_seconds":120,"exit":"D"}`.
No such candidate is selected merely because the code supports it.

The read-only adapter uses canonical relevant ingested versions, actual
observation/ingestion clocks, the existing append-only source cursor and
actual poll-history receipts. Unknown/pending journal coverage is not an
empty observation. With no eligible recorded event, every configured source
must have a recent successful poll under its existing interval; a known
eligible event can be studied with degraded source-health labeled explicitly.
Coverage means recorded observations in the authorized journal, **not**
all news or even all articles in a monitored feed. Successful polls do not
prove complete external coverage. No broader no-news conclusion or causal
news adjustment is established. Profiles conditioned on these credibility
labels (including their market_all variants) are not unconditional
market-only comparison cohorts. Ben must measure net outcomes before any
prediction of market direction, magnitude or profit can be justified.

Actual local source config, polling/ingestion, rule selection, context
deployment and forward observations remain unverified. The existing Windows
supervisor still needs the verified pattern manifest and CLI configuration;
no schedules or trading authorization changed. Context triggers continue
to be evaluated at eligible fresh quotes, not on standalone news arrival.


### Confirmed trade state as a condition for the next prediction

The optional `ConfirmedTradeStateReader` reads the existing authorized paper
reconciliation journal and matches it to the independently verified account
snapshot. It does not create a new journal, query a broker, or infer a fill
from an order acknowledgement. For the initial supported exact-option,
single-entry/single-full-exit cycle it distinguishes flat without history,
held after a confirmed BUY, and flat after a confirmed SELL. It records the
actual fill price, time, quantity, original prediction and decision IDs,
confirmation time, and elapsed time. Prior gross outcome is calculated from
the fills; realized net remains unknown unless separately reconciled actual
cost evidence identifies the same closed round trip and snapshot. Pending
claims, partial or scaled fills, incompatible clocks, and mismatched holdings
are not assumed to be completed cycles.

Supply this reader to the existing `VerifiedDecisionContext` through
`read_trade_state`. The optional `closed_trade_costs` proof is independently
verified, with snapshot ID, buy and sell order IDs, actual total cost,
observation time, evidence ID and verified flag. The existing learning cycle
uses the same current context for Pi and Joe. The forecast profile includes
the trade phase, known prior outcome and actual entry-price relation; raw
fill evidence and consumed prediction IDs remain in the forecast context.
A hold checkpoint conditioned on an actual BUY must link that BUY's prediction
IDs and exact quantity to the corresponding existing modeled episode. A
reentry forecast uses a distinct empirical cohort after a full SELL; it does
not borrow the prior flat-without-history probability. Joe checks the exact
current trade-state evidence and rejects an already consumed forecast.
Existing mandatory exits remain independent of this experimental condition.

The learning grades are still modeled quote outcomes, not actual-fill profit
grades. The actual prior fill and known realized outcome condition the next
forecast; the original modeled purchase price is not silently replaced with
an actual fill price in a historical grade. Further actual-fill outcome
grading, partial/stock/lot and cross-session support, independently verified
broker fill-clock and cost semantics, next-trigger lineage beyond the original
prediction IDs, elapsed-time cohort discovery, and post-fill/news reevaluation
on an unchanged fresh quote remain pending. The existing modeled episode
continuity and pending-path restrictions remain in force. No order execution,
risk-policy or deployment changes. No actual market profitability is asserted.


### Reevaluation after confirmed fills or new information

The existing pattern cycle checks meaningful changes to its current verified
decision context and the recorded Cronkite evidence even when no new quote
event was captured. It may reuse the **original** quote only while that
quote remains within the existing five-second freshness bound, with no
unresolved capture conflict. The actual decision clock, original quote
clock, current account evidence and canonical news coverage are distinct.
News observed and ingested after that quote may be considered at the actual
decision time; no future evidence is backdated. A verified fill confirmed
after the quote can likewise change the conditioning state.

The cycle records each distinct meaningful same-quote reevaluation
atomically, with its forecasts, modeled outcomes and observation-only
decision, in the existing learning database. Repeat timestamps, duplicate
news versions and identical state do not create another sample or decision.
Reevaluation does not append a price candle or rerun movement grading.
An entry checkpoint may use a changed conditional profile in the same open
experiment, but cannot create a second episode from the consumed entry
forecast. A linked confirmed BUY permits an immediate hold comparison even
before another price observation. A SELL changes the state for new eligible
entry candidates. New conditional checkpoints still need actual independent
support; an old immutable forecast is not a new decision. Matched contextual
terminal exits can be reviewed on unchanged fresh quotes, but a model grade
without a post-forecast exit quote remains unresolved. Mandatory exits,
position reconciliation, existing risk rules and order authorization are
unchanged.

The explicitly configured Cronkite/pattern CLI checks the existing local
journals between ordinary five-second broad learning passes, using
one-second pauses. There is no new worker or provider request. This is
bounded polling, not a guaranteed event-delivery latency; processing delays
or an expired quote require a fresh executable quote, not a fabricated
movement. The local context producer still must supply verified trade-state
and account evidence. Actual deployment, real latency, selected empirical
rules, actual-fill outcome learning, partial/stock lots and cross-session
prospective learning remain unverified or incomplete.


### DECIDE: exact trade-size and competing-opportunity comparison

`midas_core.entry_selection.compare_entry_alternatives` evaluates a bounded
set of predeclared exact quantities and competing instruments using the
existing `decide_from_forecasts` route and independently verified
`VerifiedDecisionContext` for each candidate. Each alternative supplies its
own current quote, frozen selected rule, matching forecast, exact cost model,
verified scope, gap and exit cutoff. The context uses existing Warren
assessment and separate verified spendable funds; all candidates must share
the same actual decision clock and reconciled account snapshot, with consistent
funds and risk inputs for entries. The size is selected from supported
alternatives, never by multiplying a smaller-quantity forecast or maximizing
spend alone.

Compare modeled expected USD net profit on a common estimation method,
learning window, session/outcome deadline and cost/comparison basis. Different
instruments, quantities and entry/exit patterns are distinct alternatives;
they are not pooled training observations. Same-session stock and option
alternatives can be compared when the outcome and evaluation basis match.
Until a common cross-session outcome basis is available, multi-session
comparisons are limited to sizes of the same exact instrument/profile.
Incompatible evidence is reported rather than arbitrarily ranked.

Among eligible comparable entries, prefer the highest expected net dollars;
at equal expectancy prefer the smaller purchase-plus-cost commitment.
An unresolved equal net/exposure tie is not broken by ticker or quantity.
All submitted candidates, risk rejection reasons and independent holding
reviews remain visible. A pending sell or unresolved position review is
reported separately before a next entry is chosen. The result recommends
at most one next entry against the common snapshot; after a confirmed trade
reconcile and reevaluate instead of allocating multiple purchases against
stale funds. No live or paper order authority, new risk formula, automatic
sizing threshold or risk policy change.

This is a callable observation-only comparison, not an operational
multi-size forecast producer or a portfolio optimizer. Actual historical
size-specific support, selected rules, candidate enumeration and current
runtime dispatch of the batch comparator remain pending; the current
single-quantity learning stream is unchanged. No assertion of actual profit.


### Multi-quantity forecast connection

The existing pattern session manifest may supply optional `quantity_costs`
alongside its original `costs` object. Each additional object has exactly
the same cost fields and a distinct positive quantity. Maximum eight total
quantities per instrument/session; the pattern-by-quantity cohort must fit
the existing 64-episode bound. These are explicit research candidates,
not an approved sizing policy. Existing single-quantity manifests, primary
episode IDs, and stream IDs are preserved. Do not change an unfinished
stream's configuration; reconcile and use a new eligible session instead.

One existing capture stream processes each quote once. It evaluates each
declared size using its own round-trip cost estimate, displayed liquidity,
immutable entry/hold forecasts and subsequent modeled outcomes. Correlated
quantity alternatives on one signal are separate conditional profiles, not
independent extra observations within one profile. A fill consuming one
sibling forecast consumes that same entry observation for other quantities.
A verified held position is reviewed only at its exact quantity; no scale-in
or partial exit is authorized.

For decision review call the existing service with
`tick(candidate_context=adapter, ...)` instead of `decision_context`.
The existing `VerifiedDecisionContext` accepts a third argument,
`requested_costs`, and its trusted read-only evidence producer must accept
`(reference, now, requested_costs)` and supply the independently selected
rule/profile for that exact cost record. Joe rechecks the current account,
risk, funds, quote and forecast. Different quantities must describe the same
reconciled inventory and confirmed action state. The service sends changed
current candidates across its configured streams to the existing
`compare_entry_alternatives` once per tick, at a common decision clock.
Individual routes are candidate reviews only; the batch records at most one
next entry recommendation. Its evidence is retained in
`pattern_entry_batches` with the existing retention boundary. No new
recommendation is generated on an unchanged tick. This batch covers current
changed streams, not an exhaustive ranking of all unobserved or unchanged
opportunities. An exact current forecast must exist for each supported size;
no extrapolation of profits or probabilities is allowed.

Without the trusted size-specific context callback the service continues
observation-only learning. Local configuration, actual historical size
evidence, selected rules, full holdings enumeration, current-state producer
and deployment remain outstanding. No orders, spending or risk-policy
changes.


### Account-wide holding review and stock transaction feedback

The existing `ConfirmedTradeStateReader` also accepts independently
reconciled exact stock/ETF listing evidence. Its optional `stock_history`
proof identifies the verified paper account, snapshot ID, exact listing,
evidence ID, observation time, and `complete_from_flat: true`. The
authorized existing journal must cover the complete relevant fill history,
including reconciled external transactions if applicable. Normalized stock
order terms use buy/sell with the exact symbol and explicit listing identity
in the existing approval metadata. These are local reconciliation
requirements, not assumed Webull response fields. The reader uses the share
multiplier, retains actual prior action and consumed prediction IDs, and
requires separately verified round-trip costs for realized net. Partial,
scaled, unmatched or incomplete histories remain unknown. Option behavior
is unchanged. This does not implement a stock order writer or authorize
overnight holdings.

`VerifiedDecisionContext` accepts optional `read_inventory_evidence(now)`
providing a snapshot ID and its independently verified paper-mode proof.
Its `inventory(now)` reads the immutable existing reconciled snapshot by
ID, never requesting broker data. Use the same trusted adapter with
`PatternLearningService.tick(candidate_context=adapter,
inventory_context=adapter.inventory, ...)` to audit every holding against
the existing current Joe batch, independently of purchase origin or
manifest inclusion. All holdings are reported even when no candidate
changes. A matching current HOLD/SELL recommendation at the exact snapshot
and quantity constitutes a review; absent quote, unsupported listing,
missing forecast/history, or incompatible review remain visible exceptions.
A review not generated on the current tick is not silently labeled HOLD.
The opt-in whole-inventory batch preserves the existing independent
position-review priority: a next-entry recommendation is withheld when
inventory review is incomplete or the account snapshots disagree.

This is a read-only code connection, not a verified Webull stock account
adapter. The current option-only account reader and shared execution files
in PR #29 remain untouched. A trusted stock-capable reconciliation producer,
real listing and journal coverage, actual holding-specific forecasts
(including independently acquired holdings with no linked entry episode),
partial/lot and cross-session learning, local deployment and first empirical
rules remain outstanding. Unconfigured holdings are explicitly identified,
not automatically subscribed to or assigned an invented probability. No
orders, spending or changes to approved risk/holding policy.

### Independent holding forecasts (no acquisition lineage required)

The existing stock pattern manifest also accepts a holding candidate
`{"hold_condition":"","exit":"D","incremental_cost":"0.50"}` (illustrative,
not a selected strategy). The optional movement condition describes the
current observed sequence, not the purchase trigger; an empty condition
starts at any eligible fresh quote. The exit may also use the existing
contextual exit definition. Incremental cost is the explicitly modeled
additional expense of holding until the proposed exit rather than selling
now, in USD for the exact quantity; common closing expenses cancel. It
must be justified separately for each configured size (a shared value is
appropriate only if the same incremental cost is supported for those sizes).
No acquisition price or past realized profit is imputed.

The existing Pi/Ben ledger freezes a hold forecast from the current
executable bid and grades later matched exit bid minus that checkpoint's
bid times shares, minus incremental expense. The result is additional
net value versus selling now, not total profit from purchase. Profiles
and grades distinguish this basis from purchase-linked episodes; unresolved
paths and insufficient bid liquidity remain explicit. The same observation
cycle supplies these forecasts to Joe, who checks independently verified
inventory, matching frozen holding profile, quantity, costs and cutoff.
An unknown acquisition history does not by itself prevent an independent
holding comparison; profiles explicitly conditioned on confirmed prior
actions still require matching trade state. No BUY is inferred. The
existing mandatory closing restrictions take precedence.

These are same-session counterfactual outcomes, not actual sale fills.
Unknown entry lineage is not evidence of a flat account. Actual candidate
selection and cost verification, independent hold-profile producer,
local stock reconciliation, cross-session forecasts and operational
deployment remain pending. No risk or overnight holding policy changes,
orders or spending.

### Consecutive-session holding research

For independently verified regular-session stock/ETF holding-only plans,
the existing manifest accepts an explicit continuation policy, for example
`"continuation":{"scope":"verified-stock-research-scope","carry_per_session":"1.25","max_sessions":3}`.
Values are illustrative, not selected rules or approved costs. Carry is
the modeled additional USD expense for the exact position per exchange
session crossed; the existing incremental holding expense is charged
once when comparing the future exit to each sell-now checkpoint.
The bounded horizon limits a research path, not an instruction to hold
or liquidate after a predetermined duration.

Adjacent matching plans (same exact listing, provider/size semantics,
candidate definitions, costs, window and continuity policy) must be
explicitly configured. The first plan can start intraday; each successor
starts at its verified regular opening. Session edges must be observed
within the existing gap bound. Weekends and exchange holidays do not
constitute missing sessions. The same episode and forecasts persist
through a verified next opening, including restart. The intraday movement
sequence resets at the boundary, but the price difference contributes
to incremental value, not a fabricated intraday candle. Contextual exits
can match at the first verified opening observation.

Each forecast retains its checkpoint's session, elapsed session state,
and modeled cost basis. Grades use the future exit bid less the checkpoint
bid, less additional holding expense and carry since that checkpoint.
Actual elapsed seconds and exchange sessions crossed are reported.
Missing edges, unmatched plans, gaps, and exhaustion of the research
horizon without an observed exit remain unresolved; no synthetic sale.
Same-session/option plans retain their existing behavior.

Only the existing independently verified overnight authorization in
Joe's actual holding context permits the multi-session decision route.
The research scope or a manifest flag cannot authorize an overnight
holding; without permission multi-session forecasts are not used for
a HOLD recommendation. Existing mandatory option and unauthorized stock
cutoff checks remain in place. Forecasts are still observation-only
and not actual fills. Real data support, carry-cost verification,
selected rules, account reconciliation and deployment remain outstanding.

### Confirmed terminal partial fills and multiple execution lots

The existing read-only confirmed trade-state adapter accepts optional
`lot_evidence` from the trusted reconciliation producer, in addition to
the existing stock history scope when applicable. This is normalized
independent evidence, not an assumed provider response. It must identify
the account, exact instrument, current snapshot ID, verified flag,
observation time, evidence ID and the complete chronological list of
executions. Each execution supplies a unique execution ID, existing
order ID, actual integer quantity, price, fill time, allocations, and
allocated_cost. Every execution must reconcile exactly to the journal's
terminal cumulative filled quantity, weighted price and last fill time,
with verified approval and confirmation clocks. No pending order is
treated as terminal, and a canceled remainder is not a completed fill.

A BUY creates a lot with its own execution and prediction lineage.
A SELL explicitly allocates quantities to prior buy execution IDs.
The adapter does not choose FIFO, average-cost allocation, or any tax
lot policy. The verified allocation must cover the entire executed sale
without exceeding available lots. Residual quantities must match the
current independently reconciled inventory. Remaining acquisition
basis is gross fill-price basis, not a fee-inclusive or tax basis.
The last realized gross/net result refers to the last sale execution,
not the whole position or account. The normalized allocated_cost is
the independently reconciled total expense attributable to that
execution, including allocated acquisition and sale costs where
applicable; if it is absent (null), net remains unknown. The legacy
single round-trip cost proof is not combined with lot evidence.

The existing prediction profile distinguishes held after buy, held
after a partial sale, and flat after full exit; it includes the
verified lot basis, remaining-lot count category, prior realized
outcome and whether the last order was only partially filled.
Raw lot details and realized sale lineage are retained in the
current forecast context and change-sensitive reevaluation signature.
A residual stock holding uses the existing independent sell-now
candidate at its exact remaining quantity, rather than recycling
a full-size purchase-linked forecast. A purchase-linked forecast
requires compatible original full-size acquisition lineage.
Missing or inconsistent allocations remain unresolved.

This is observation-only support. The actual broker execution-detail,
lot allocation and cost producer still requires local verification.
Pending/open partial orders, unmatched complex option holding forecasts,
actual-fill grading and operational deployment remain outstanding.
No new authority to scale in, place partial exits, choose tax lots or
change overnight/risk policy is introduced.


### Ben feedback regardless of trading

The existing service returns a bounded `ben_feedback` page for grades
matured during its tick. Ben's `pattern_feedback(ledger, since=..., through=...,
matured_only=..., after=..., limit=...)` reads the existing forecast/grade
records for an explicit clock range. Follow the continuation for a complete
frozen review; repeated reads are not additional learning observations.
No new outcome estimator or evidence database is introduced.

Current single decision routes record exact matched forecast lineage,
including an abstention before a forecast passes all screens. Batch
candidates link only after the final comparison and inventory review.
Recommended, selected, screened-out, not-selected, no-trade and holding
reviews are observation-only labels, not actual fills. Positive modeled
unselected outcomes remain opportunities for investigation, not proof
that a risk rejection was wrong. Forecasts without a linked decision
remain unlinked, even if profitable. Pending/unresolved grades remain
visible. The existing forecast profile is the unit of learning; multiple
decision links never multiply the underlying grade. Older records without
explicit links are not retroactively classified. The existing grade-based
probability feedback operates whether or not a decision was recorded.

Links are retained with their forecast and removed by existing retention.
Actual reconciled fills, recurring rule proposals from current feedback,
validated adaptive promotion and operational acceptance remain separate
steps. No orders, spending or risk changes.
