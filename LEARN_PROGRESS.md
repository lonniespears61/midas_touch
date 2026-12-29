# MIDAS LEARN progress

Updated **2026-12-29 23:05 UTC**. DATA accessibility inventory complete and published. Prior research/development suspended; trading remains suspended.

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
