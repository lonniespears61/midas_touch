# MIDAS LEARN progress

Updated **2026-12-29 23:04 UTC**. Trading suspended. Current assignment: DATA accessibility inventory only; prior development/research suspended. No orders, purchases, service changes or new programs.

## DATA accessibility inventory — initial publication

Previous development/research is suspended at its saved continuation points. This assignment only inventories existing data. **GREEN** means the stated data/access capability is verified; **RED** means a specified coverage or access requirement is missing. Raw local files are not accessible to ChatGPT merely because their paths appear here. GitHub permits independent review of this metadata and existing published reports; source-specific permission for additional market-derived distributions or article content is not established, so none is newly exported.

| Dataset | Existing data/location | Range/fields already verified | Latest verified collection | Status / missing data | ChatGPT independent access / next inventory check |
|---|---|---|---|---|---|
| SPY options | C:/PremarketResearch/raw/OPRA.PILLAR/WP2H; C:/Dev/midas_data/webull-evidence.sqlite3 | Historical 67 sessions, July 29–October 30, 2026: exact contract mappings, interval timestamps, bid/ask and sizes. Webull captures include identities, quotes and bars. | Existing evidence confirms collection on Dec 28; overall collector cycle Dec 29 14:03:20 UTC, not yet a fresh option-specific check. | GREEN local archive readable; RED complete current quote coverage, size semantics and costs. | GREEN metadata/prior reports; RED direct local rows and unverified additional redistribution. Next bounded check: option capture timestamps and field names. |
| Short-term stocks / holdings | C:/PremarketResearch/data/raw/EQUS.MINI/WP2H; C:/Dev/midas_data/collector-private.sqlite3 | Existing all-stock historical OHLCV deliveries; current holdings journal is private. Precise delivery ranges to be copied from existing manifests. | Previous indexed check found no US_STOCK snapshots; no fresh brokerage reconciliation claimed. | GREEN historical archive presence; RED executable stock quotes and verified current holdings/account reconciliation. | GREEN metadata; RED local data/account details. Next bounded check: delivery metadata and sanitized journal timestamps/count only. |
| FMP-style stocks | Existing PremarketResearch scanner outputs/code and same EQUS archive; Webull evidence journal | Historical prices/volume are available; dated public float, eligible candidate inventory and executable quotes not established. | Latest verified collector reports dated-public-float/prior-close eligibility gap. | RED current FMP admission and complete candidate data. This is not a verified FMP-vendor dataset. | GREEN gap/manifest metadata; RED independently reviewable admitted-candidate evidence. Next: reuse existing manifest and check latest collector inventory metadata only. |
| News | LocalAppData/Midas/Launch/cronkite.sqlite3; C:/Dev/midas_data/spy-learning.sqlite3; C:/Dev/midas_data/MIDAS_historical_news_pilot.zip | Versions, first-seen/publication clocks, source/relevance/credibility metadata, durable polls and downstream descriptive windows. Exact journal range pending bounded endpoint check. | Five configured sources polled successfully Dec 29 14:00:37–14:01:30 UTC. | GREEN configured-source collection; RED comprehensive coverage, historical first-seen completeness and verified no-event controls. | GREEN metadata/prior reports; RED direct journal/articles. Next bounded check: earliest/latest observations and latest poll status. |

No new aggregate market-price or article example is released without established redistribution permission. Operational examples and source metadata will complete this table. Existing research findings below are preserved history, not new research in this assignment.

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

## Current learning activity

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

## Next activity / exact continuation point

Use C:/Dev/midas-decide (existing codex/decide-replay branch) for isolated offline research; preserve C:/Dev/midas-ops-recovery unfinished edits. Source journals in C:/Dev/midas_data remain read-only to research. Paired forecast comparison complete. Completed OPRA results are in C:/Dev/midas_data/learn-overnight/opra-full. News audit complete. Next: variable/event-driven holding research. Reuse research/learn_option_quotes.py; complete research-code regression before merge. Keep quote-to-quote models separate from fills; unknown costs remain explicit. Do not reopen DECIDE/TRADE baseline development.

## Activity history

- **2026-12-29 06:21 UTC:** Operational check completed and initial dashboard published. Current market/news/learner processes healthy for their scopes; complete quote coverage and external supervision remain RED. Dec 28 SPY regular bars complete; zero SPY capture backlog. Existing local operational-check.json saved under C:/Dev/midas_data/learn-overnight. No service changes.

- **2026-12-29 06:24 UTC:** Matched actual forecast study completed; previous-move conditioning worse by 0.008678 Brier overall. No adaptive promotion. Native installed DBN decoder verified available; earlier __version__ AttributeError was only a version-property probe, not a decoder failure. Starting actual option-price research.

- **2026-12-29 14:04 UTC:** Published full 67-session option findings and five-day block uncertainty; all three tested conditional models worse than baseline on all days. No promotion. Collector/news/learner active; learner cursor advanced to 3,080. PR #96 audit integration completed; existing branch retained for uncommitted LEARN utilities.

- **2026-12-29 14:06 UTC:** News audit published: 87 probes, 62 completed, 16 completed retrospective windows excluded from prospective support; 46 prospective probes collapse to 16 unique windows. No verified no-event controls or news probability improvement. Research utility regression running; next independent work is event-driven holding.

- **2026-12-29 — GitHub integration:** PR #104 and #105 passed regression and merged. Existing Cronkite context rejects incomplete poll windows as no-event controls; Ben exposes bounded matched market-only/news-conditioned outcome comparisons with missing/unscored/mismatched evidence explicit. Code capability GREEN; actual comparison and continuous-service integration RED. No news weighting promoted, no local deployment or fresh collector check performed.
