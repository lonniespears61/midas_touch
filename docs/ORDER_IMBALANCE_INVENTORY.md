# Order imbalance evidence inventory

Owner approved read-only inventory, issue #11 claim 7902880718. This report records capability and data availability, not a historical prediction experiment. No reserved quote or price outcomes opened.

## Existing evidence

- Google Drive shared backup, SHA256SUMS-440-files-20261213.txt (440 entries): 163 daily OHLCV-1m DBN filenames, 67 CBBO-1m DBN filenames, one large market-wide OHLCV archive, associated metadata, checksums and other files. No underlying equity BBO/MBP/MBO/trades DBN filenames located. Earlier March–July archive and early SPY-only batch are OHLCV, not quote history. Scope is inspected backup inventory, not proof no other data exists anywhere.
- OPRA.PILLAR/WP2H lists 67 batch directories; the backup index lists 67 CBBO-1m payloads. Acquisition records specify July 29–October 30 2026, standard same-day SPY options. Databento documents bid/ask price and size fields in CBBO-1m. These are options, not underlying SPY shares; their payloads remain sealed. Presence/schema is verified at inventory level, not content coverage or integrity re-verification.
- Main repository midas_core/paper_quote_probe.py, option_quotes.py and webull_bulk_quotes.py normalize prices, quote timestamp and delay; reviewed paths do not preserve both displayed quote sizes. docs/paper-quote-verification.md documents a stock snapshot and a call/put sample, not a historical equity order book. docs/checkpoints/2026-12-03-webull-entitlement.md leaves underlying ETF entitlement open. Prior option non-display subscription is not proof of equity quote access.
- Official Webull Market Data API FAQ: Nasdaq Basic non-display OpenAPI for US stocks/ETFs Level 1; Nasdaq TotalView for depth greater than one. The latter is Nasdaq venues only, not consolidated market depth. Sandbox data requiring paid subscription defaults to 15-minute delay absent corresponding entitlement. QUOTE/SNAPSHOT pushes approximately every 300 ms when changed, coalescing intervening updates; reconnect gaps are not replayed. The documented latest stock depth endpoint returns bid/ask data, but current authenticated access, SPY size fields, delay and actual receipt-time freshness were not tested here.

Sources checked December 20, 2026 (owner local date):
- https://developer.webull.com/apis/docs/reference/quotes/
- https://developer.webull.com/apis/docs/market-data-api/faq/
- https://developer.webull.com/apis/docs/market-data-api/data-streaming-api/
- https://developer.webull.com/apis/docs/market-data-api/overview/
- https://databento.com/docs/schemas/bbo
- https://databento.com/docs/datasets/equs-mini

## Proposed next objective

Implement a standalone mathematical research component, separate from trading engine, for displayed top-of-book imbalance I=(bid_size-ask_size)/(bid_size+ask_size), in [-1,1]. This is displayed resting liquidity, not executed buy/sell volume or signed event-by-event order flow. Reject missing, invalid, stale, crossed or delayed quotes; preserve exchange/receipt timestamps and feed identity, exact instrument and missing-data coverage. Do not substitute last-trade timestamps for quote freshness. Evaluate snapshot imbalance against matched pooled probability baselines and previously identified price/magnitude features with predeclared horizons and actual subsequent outcomes; use whole-session comparisons and chronological validation. Webull snapshots cannot reproduce every order-book event or original next-tick studies exactly.

First verify whether existing equity OpenAPI entitlement and a read-only Level 1 SPY quote can supply both sizes with reliable timestamps and no delay, during a normal market session, without starting the suspended runtime or interfering with Codex. If unavailable, report entitlement or data dependency and zero-cost alternatives; do not purchase. No Level 2 purchase needed merely to define top-of-book imbalance. Existing OPRA reserve remains untouched; using option imbalance to forecast underlying direction is a different hypothesis needing a predeclared protocol and appropriate development data. Do not silently repurpose the reserve.

Status: GREEN inventory complete; RED empirical order-imbalance validation and reliable directional advantage. No broker calls, activation, spending, Codex, strategy or mechanical engine changes. No synthetic or empirical performance claimed.
