# WP2G — Historical data acquisition feasibility

November 26, 2026 · Management review · All amounts are gross USD estimates before credits.

**Recommended allocation: $56.01 of the $60 credit, leaving $3.99.** The combination below includes equity bars, equity quotes and SPY options quotes. Its $46.59 bar component covers a year of SPY minute bars through October 28, the full additional market-wide quarter, and the two extra market-wide dates needed for WP2F's proposed evaluation through October 30. It reuses the owned 90 sessions and buys SPY alone for the early gap. The exact three-month package without the two extra dates is $45.16. Defer the $65.80 early market-wide backfill until cross-sectional development needs that history. Price options and low-priced equity execution studies separately from underlying signal research.

## What the local sources actually support

I inspected the original rule image and the two populated ranges of the paper-trade workbook, then reconciled them with [Premarket source notes](PREMARKET_SOURCE_NOTES.md) and the scanner inventory in [WP2F](WP2F_EVIDENCE_READINESS.md). The targeted local search covered PremarketResearch, Downloads, OneDrive and mounted My Drive. These were the two specifically attributable TWOWS artifacts found. No authenticated FMP alert log, timestamped complete trading blotter linked to these examples, or version history emerged. Generic order exports cannot establish which alerts an operator saw. Original images, worksheets and trade records stay local.

| Source and evidence class | Finding | Implication for research |
|---|---|---|
| TWOWS time-of-day image, directly observed instructions | Weekdays excluding holidays, Eastern time. Describes early spikes around 04:00–06:00, a 06:45 cutoff, renewed activity from 07:00 toward 09:45, and 07:00–08:00 releases that can fade into the open. A premarket-high break is a proposed exception. | Record first observable release, first completed trigger and subsequent eligible exit separately. A timestamp on a price spike cannot establish a news release. |
| Same image, overlapping timing instructions | A 09:25 cutoff and small-account wait to 09:45 coexist. Later windows include post-10:00 premarket-high breaks, 13:00–14:00 retests, hour marks and the 15:00 hour. The image gives a 15:50 flatten instruction and a distinct 16:05 opportunity with no overnight hold. | Keep the early/open, late-session and 16:05 ideas as separate candidates. The source does not resolve priority or a precise maximum holding time for the last entry. Include late exits and failed exits. |
| Same image, examples and context | Starting-price examples around $2–3, $6–7, $20–30 and a low-priced decimal range with ambiguous cent notation. It gives aspirational target examples and mentions locates and sector/theme. | Do not interpret examples as measured returns, precise penny-stock units, locate availability or a common price ceiling. Archive broad price coverage. |
| TWOWS-PaperTrades.xlsx, observed annotations | Two small used ranges (A1:K18, A1:C22, file modified July 11, 2024). VRPX example labels a spike at 7:12 followed by rises and retreats. Notes record float of one million shares or less, ask about low volume and a 7am drop, flag competing “distraction” stocks and caution against adding to an extended move. | Treat ≤1,000,000 public-float shares as configurable. Low-volume cutoff and the recorded times' date/zone are unresolved. The workbook cannot establish fills, source authorship, alert latency or the denominator of unsuccessful opportunities. |
| FMP, owner recollection | Under $4 per share. | Preserve strict < $4 as a configurable candidate independent of the TWOWS float threshold. Compare <$1, $1–<2, $2–<3, $3–<4 and ≥$4 controls as of decision time. |
| Existing PremarketResearch, implemented experiments | 06:00–09:29 ET, ≤$2, gains ≥20% or ≥15%, volume ≥250,000. Existing markers cover premarket-high and consolidation breaks, pullback renewal, higher lows/new highs, volume, price and percent acceleration, and VWAP reclaim. Existing work includes profit, loss, trailing and timed exits. | Reuse event definitions and previously exposed dates. Add the 04:00–06:00 coverage check before interpreting early activity. Pre-spike low volume, cumulative volume and public float are three different measurements. Reconstruct competing names from the contemporaneous universe. |

Local originals: `G:\My Drive\Finance and Records\Investing and Trading\twowsRules.png` and `C:\Users\Lonnie Spears\OneDrive\Documents\Finance and Investing\Trading\TWOWS-PaperTrades.xlsx`. Provenance beyond the artifact labels and notes remains unverified.

## Comparable estimates

Authenticated historical `metadata.get_cost` requests used the existing project configuration. Dates below are UTC with the start included and end excluded. A date pair denotes midnight-to-midnight bounds unless a local clock is given. The anchor year is October 29, 2025–October 29, 2026, chosen to put a full additional quarter immediately after the archive. Estimates use unrounded values before summing. Actual delivery charges can vary. Cost and symbology metadata disclose neither prices nor research outcomes. [Cost endpoint](https://databento.com/docs/api-reference-historical/metadata/metadata-get-cost)

| EQUS.MINI OHLCV-1m scope | Interval | Gross estimate |
|---|---|---:|
| SPY alone, whole year, standalone comparison | 2025-10-29 to 2026-10-29 | $0.07116 |
| All symbols, early missing block | 2025-10-29 to 2026-03-19 | $65.79601 |
| All symbols, owned archive, 90 sessions | 2026-03-19 to 2026-07-29 | $0 incremental |
| All symbols, additional quarter, 65 sessions | 2026-07-29 to 2026-10-29 | $45.13123 |
| All symbols, both missing blocks, one-year archive | early block + quarter | **$110.93** |
| SPY alone, early missing block for staged purchase | 2025-10-29 to 2026-03-19 | $0.02649 |
| All symbols, optional two-day extension through Friday October 30 | 2026-10-29 to 2026-10-31 | $1.43190 |
| All symbols, premarket through early post-close, same 65 sessions | 04:00–16:10 ET per session | $44.98724 |

The windowed estimate sums individual days (08:00–20:10 UTC during this quarter). Its $0.14 saving gives up later exits. Prefer full days. The July 28 prior-close anchor is already owned; later anchors are inside the acquired window. A previous regular-session last trade may differ from the official close. Preserve the reference and its source, session calendar, early closes, daylight-saving conversion and end-exclusive cutoffs. A 16:10 cutoff gives five minutes after a 16:05 idea. It cannot establish later exit feasibility. For any later order specified in local time, include all UTC partitions intersecting the desired exit horizon.

### SPY same-day options

OPRA.PILLAR `SPY.OPT` parent symbology was resolved in short date blocks. For each session, select raw symbols with the space-padded standard SPY root and that day's OCC expiration, all strikes and both rights. Request the cost for each date and exact symbol group, in chunks of up to 1,000, then sum. Weekdays in these windows exclude September 7. Counts below are requested contract-days. A mapping or nonzero aggregate price provides no assurance of a fresh two-sided quote in every series.

| Scope ending October 29 exclusive | Sessions | Contract-days | CBBO-1m consolidated minute snapshots | CMBP-1 consolidated top-of-book updates |
|---|---:|---:|---:|---:|
| From September 29 (one month) | 22 | 7,476 | $0.48210 | $19.84177 |
| From July 29 (three months) | 65 | 23,474 | $1.40300 | $51.23198 |

For October 29–30, the extension adds 796 contract-days at $0.06105 for snapshots or $3.17752 for event quotes. The staged equity package plus quarter-length event quotes and those two extra sessions totals **$101.00** before credits. These are alternative schemas. Buying all expiries at minute resolution would cost $18.19 and $52.14 respectively. Minute snapshots suit coarse spread and availability checks. Event quotes support decision-to-order latency, bid/ask size, quote age and adverse spread changes. Even event quotes cannot prove fills, available queue priority or atomic multi-leg executions. Require decision-time eligible contracts, dated definitions including multiplier/deliverable, synchronized legs, fees, slippage and broker reconciliation before net P&L claims. A later-expiry strategy needs a separate contract universe and estimate. Use the local recovered equity bars for signals. Keep OPRA data in a separate schema-aware reader and use UTC clocks for joins. [OPRA specifications and OCC mapping](https://databento.com/docs/datasets/opra-pillar) · [Consolidated snapshot semantics](https://databento.com/blog/opra-improvements-coming-soon)

### Historical quotes for low-priced equities

For the additional quarter, all-symbol EQUS.MINI `bbo-1m` costs **$55.02** and `mbp-1` **$2,287.93**. These are reproducible whole-universe budgets. A fixed SNDL symbol request priced at $0.00455 and $0.01519 respectively. VRPX returned zero for both requests, which leaves its coverage unconfirmed. Neither name was selected by inspecting quarter prices. Two individual symbols cannot support a market-wide per-name extrapolation.

The economical route is to screen full-universe bars point in time, retain matched controls, freeze the symbol/date list and then reprice only relevant quote windows. A retrospective list based on current prices or surviving tickers would lose delistings, renames and failed candidates. Preserve dated instrument mappings, split history, missing prints, halts and stale quotes. Verify eligible asset classes and 04:00 activity on already-exposed dates; OTC coverage and a quote for every thin name remain unverified. EQUS.MINI aggregates component venues and includes odd-lot size at its best prices. Its spreads and volumes can differ from a consolidated national feed and the broker's executable market. A carried-forward minute close cannot demonstrate liquidity. [EQUS.MINI feed and schema specifications](https://databento.com/docs/datasets/equs-mini)

## Reference data, coverage and rights

| Resource | Finding and acquisition consequence |
|---|---|
| Point-in-time public float | No verified Databento historical equity field or price for freely tradable **shares** per class as known on a past date. Security Master supplies identifier mapping. Shares outstanding and the market value of non-affiliate holdings do not directly give this quantity. Before float-filtered validation, obtain field definition, effective and publication times, revisions, split policy, delisted coverage, license and a written price. Sparse as-filed issuer/SEC disclosures may support manual development checks. Mark unknown float explicitly. [Security Master](https://databento.com/security-master) · [SEC filing access](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) |
| Corporate actions | Databento offers point-in-time updates via a separate reference product. Standard covers 1,000 ISINs with $1 per additional symbol per month and an annual term. The launch announcement cited pricing from $299/month ($3,588 for 12 months at that rate). Current base price, back-history entitlement and account total require confirmation. No reference subscription is included in the bar or quote budgets. Request split, reverse split, rename and delisting coverage with publication/effective dates and revisions. Use the version known at decision time. The product allows internal display/non-display use and restricts external file/API redistribution. [Current terms](https://databento.com/corporate-actions) · [Launch price](https://databento.com/blog/corporate-actions) |
| Market data coverage | Dataset metadata spans March 28, 2023 through November 26, 2026 05:00 UTC for EQUS.MINI and April 1, 2013 through November 26, 2026 00:00 UTC for OPRA.PILLAR. Dataset bounds cover the quoted periods. Per-schema, symbol, minute, feed-condition and extended-session completeness still need manifest and quality checks. The existing [WP2A recovery](WP2A_DATA_RECOVERY.md) establishes local DBN equity-bar compatibility. A different record layout requires schema-specific checks of timestamp, price scale, size, missing values and mapping on exposed samples. |
| Licensing and credits | Databento describes EQUS.MINI as free of exchange license fees, including non-display use. OPRA and other publishers have dataset-specific rights. Verify account classification, internal historical use, retention and any intended redistribution in License Manager before a later order. Keep licensed records local. The owner verified **$60 available, expiring February 2027**. The exact expiration day and any product-specific restrictions were unspecified. The allocation below assumes eligible historical usage and an unchanged balance at order time. [EQUS.MINI license description](https://databento.com/blog/databento-us-equities-mini-now-available) · [Provider licensing and prices](https://databento.com/pricing/) · [Billing guide](https://databento.com/docs/portal/billing) |

## Allocation of the verified $60 credit

**Recommend the $56.01 combination.** The $46.59 equity-bar component combines $45.13123 for the additional market-wide quarter, $1.43190 for October 29–30 and $0.02649 for SPY before the owned archive. SPY is included on all market-wide dates. Add the following non-overlapping quote requests:

| Increment | Decision it supports | Gross estimate |
|---|---|---:|
| OPRA CBBO-1m, all standard SPY 0DTE strikes and both rights, July 29–October 30 inclusive | Sealed quarter plus both remaining evaluation dates. Coarse two-sided spread and quote-availability study across 67 sessions. | $1.46405 |
| EQUS.MINI BBO-1m, all symbols, July 20–24 inclusive | Five development sessions aligned to owned bars. Observe spread and displayed size in premarket candidates, failed candidates and controls without selecting today's survivors. | $4.20923 |
| OPRA CMBP-1, SPY same-day series, July 20–24 inclusive | Event-level bid/ask development pilot on the same five sessions. Check intervening updates and latency assumptions before opening the later evaluation. | $3.74995 |

The two July pilot prices are new authenticated metadata estimates. Equity quotes use one all-symbol request with UTC bounds July 20–25. Options use the daily expiry filter above (five sessions, 1,738 contract-days). Minute options snapshots for that same pilot would be $0.10335; derive them locally from event data if needed. All-symbol equity MBP-1 for the pilot alone was $171.28. Choose minute equity quotes now and reserve the estimated $3.99 for a later, metadata-priced shortlist of equity event quotes with controls. A budget reserve does not consume credit. The pilot supports low-price liquidity research. Qualification under the one-million-share float criterion still requires dated public-float evidence.

| Acquisition combination (each row starts with $60) | Gross | Credit used | Credit left | Cash required |
|---|---:|---:|---:|---:|
| Shared bar coverage only | $46.59 | $46.59 | $13.41 | $0.00 |
| Shared bars + 67 sessions of SPY 0DTE minute snapshots | $48.05 | $48.05 | $11.95 | $0.00 |
| **Recommended: preceding row + both July development pilots** | **$56.01** | **$56.01** | **$3.99** | **$0.00** |
| Shared bars + one month of SPY event quotes (September 29–October 28) | $66.43 | $60.00 | $0.00 | $6.43 |
| Shared bars + SPY event quotes for all 67 sessions | $101.00 | $60.00 | $0.00 | $41.00 |
| Shared bars + quarter of all-symbol equity minute quotes (through October 28) | $101.61 | $60.00 | $0.00 | $41.61 |
| Complete market-wide bar year alone (through October 28, excluding owned dates) | $110.93 | $60.00 | $0.00 | $50.93 |

Totals use unrounded estimates. Credit utilization is the smaller of gross cost and $60. The table excludes unquoted license or reference charges. Corporate-action subscription pricing requires a current vendor quote; the published starting-price benchmark alone exceeds the credit. No verified Databento historical share-float product could be priced. Allocate no credit to either pending confirmation. Keep holdings, controls and symbol changes point-in-time; seal reserved outcomes under WP2F. Historical broker fills and actual costs remain necessary for execution claims.

**Approval status.** All rows are proposals. Before any authorized order, refresh estimates, confirm applicable credit and usage limits, and compare requested datasets, symbols, schemas and dates against the local manifest. Prefer the smaller $48.05 package if management wants to defer both development pilots. Actual gross spend and credit used in WP2G were **$0.00**. No historical market payloads were requested or reserved outcomes inspected. Trading logic and local licensed data were preserved.
