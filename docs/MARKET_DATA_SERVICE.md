# Independent Market Data Service

This extends the authenticated collector from `codex/webull-readonly-collection`
without importing probability research or starting the trading engine. Existing
SDK, account selection, option identity checks, contract validation, calendar,
request budget, six-calendar-month cutoff, process lock and Telegram transport
are reused. The existing staging database is preserved.

## Source contract

The authenticated host remains `api.sandbox.webull.com`. The explicit feed ID is
`webull.openapi.sandbox.market-data.v3`; prices are `unadjusted_trade_price`.
Webull documents sandbox market data as delayed by default and entitlement-based,
not synthetic fills. UTC minute timestamps identify bar starts; minute prices are
unadjusted. See the [market-data overview](https://developer.webull.com/apis/docs/market-data-api/overview/),
[bar clock FAQ](https://developer.webull.com/apis/docs/market-data-api/faq/), and
[historical bars reference](https://developer.webull.com/apis/docs/reference/historical-bars/).
The local bridge uses those verified conventions and actual capture receipts.
It never treats a sandbox order fill as an observed market price.

`captures` retains the original six-column interface, including canonical UTC
microsecond receipts. SPY `US_ETF/history/received_unverified` payloads contain
actual completed `bars`, provider delay, feed and price basis. The installed
Pi/Ben bridge reads this table using SQLite `mode=ro` and writes a separate
`spy-learning.sqlite3`. No historical receipt or forecast is backdated.

`market_bars` deduplicates by category/symbol/start timestamp and preserves first
receipt. Provider corrections are separate `bar_corrections`; no silent rewrite.
Raw history response captures intentionally preserve response-level evidence.
Snapshot fields are allowlisted; absent fields and delay remain unknown.
Contract metadata retains actual expiration, strike, right, underlying and
multiplier. Account quantities live separately in `collector-private.sqlite3`;
no account IDs, balances, credentials or signed requests enter market records.

`collector_cycles` is a durable minute claim and completion checkpoint.
`collection_gaps` distinguishes recovered SPY bars from unavailable historical
quotes. Recovery is bounded to recent history responses and two days of missing
minute detection; older outages retain a summary. Per-contract missing requests
are explicit. Option symbols rotate fairly in bulk batches of 20 under the
existing 25 archive / 30 total request allowance; full-chain minute coverage is
not promised when the universe exceeds that allowance.

The premarket ranking is discovery only. A private optional eligibility file is
a bounded list of dictionaries requiring symbol, price, previous_close,
public_float, price_at, previous_close_date, public_float_asof, and source and
available_at fields for each input. Price must be fresh within two minutes,
public float within one day, and close dated to the previous exchange session.
Shares outstanding are never substituted for public float. Missing evidence
rejects eligibility. Existing local scanner code found was historical research,
not a live eligibility feed. FMP means Follow My Predictions. No subscription
or additional provider was acquired.

## Operation

Use the existing Python environment with `-B -m midas_core.collector_service
--learn`. Each invocation is bounded; the independent Windows task invokes it
once per minute. Calendar gates permit premarket, regular hours and a 20-minute
post-close finalization window. Closed-session runs make no broker calls.
`--probe` is an explicit one-shot closed-session diagnostic, not a fresh feed
claim. `--stop` and `--resume` persist a planned pause without changing trading
tasks. The same staging-path process lock excludes overlapping workers and
request timestamps preserve the budget across restarts.

Only managed collector databases are subject to this service's retention.
Six-calendar-month expiry applies to raw captures, canonical bars, corrections,
gap/cycle records and protected holdings. No raw backup is created or uploaded;
unmanaged external backups are not assumed compliant. Learning-ledger retention
and correction reconciliation remain owned by the learning interface owner.

## Local verification evidence, December 21

- Existing SPY history was accepted by the integrated read-only bridge with
  actual feed identity and bar-start convention. No prospective forecast was
  manufactured after the regular session closed.
- Authenticated cash sandbox holdings returned an explicit empty list.
- Actual same-day discovery returned 346 SPY contracts and confirmed terminal
  pagination. Both expiration bounds are required by the installed endpoint;
  `start_date` alone includes later expirations despite its SDK docstring.
- Actual option snapshots were stored; coverage and missing fields remain
  measurable in the private journal. All contract coverage is not implied.
- Telegram confirmed private delivery of a collection failure alert. No raw
  provider error or credentials were included.
- A terminated diagnostic process left SQLite integrity intact. Restart uses
  the same minute claims, request budget and canonical bar identities.
- Targeted store, retention, eligibility, process exclusion, alert retry and
  read-only bridge checks passed before the final scheduling increment.

No main integration or complete-session/forward-learning acceptance is implied
by these bounded observations. See the pending requirements in OpenIssues.md.

## Historical news registration

The owner's `MIDAS_historical_news_pilot.zip` was verified and extracted to a
private research directory. All seven expected files are present; archive and
member SHA-256 digests are registered in the private data inventory. README and
expanded results agree with the supplied 96 sessions, 37,080 bars, 133 releases,
and 52 comparisons across 48 dates. Brier scores are 0.466537 market-only and
0.580111 release-conditioned. No news probability adjustment is justified.
No scripts ran, acquisition occurred, or prospective evidence was created.
