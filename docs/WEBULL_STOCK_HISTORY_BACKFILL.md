# Low-float stock historical backfill

Owner direction: collect up to 30 completed trading days; study the path from the
prior official close to 03:00 Eastern and then later buy/sell windows. Reuse
the collector database, request budget, exclusive lock, session calendar and
canonical bar writer. This is a read-only Webull market-data operation that
adds existing-schema local records; no orders, deployment, scheduler change,
new provider, purchase, credentials in source or raw-data publication.

## Local input and execution

First recover the existing stock inventory and any historical universe from
authorized data (including the existing all-symbol archive). Create a private
JSON manifest with a factual source and either `symbols` (one common universe)
or `by_date` (explicit per-day stock candidates). For example, the following
illustrative input is synthetic, not a market universe:

```json
{"source":"synthetic example only","symbols":["ABC","XYZ"]}
```

For dated input, every requested exchange session must have a key; an explicit
empty list records that no candidates were supplied, not that there were no
gainers. The source must identify the known historical coverage; a list of
current winners is not a point-in-time market-wide sample. Keep the manifest
and market rows local. Use the prior-close/03:00 rules to rank the recovered
universe only after data is available; a top-20 market-wide claim requires
a verified market-wide historical denominator.

From the existing local checkout and venv, after providing the real local
manifest, first plan without any provider call or database modification:

```powershell
python -m research.webull_stock_backfill --database C:/Dev/midas_data/webull-evidence.sqlite3 --universe C:/Dev/midas_data/stock-backfill-universe.json --end-date 2026-12-30 --days 30
```

Only with verified existing entitlement and authorized scope, run the same
command with `--execute --max-batches 1`. The existing lock and shared request
budget apply. Confirm the returned source fields and receipt from the initial
batch before resuming; subsequent bounded invocations may use up to four batches
per call. The program resumes from its manifest/date/window/batch checkpoint.
No auto-deploy or scheduled run is introduced. Existing pause state blocks
execution. A provider exception stops the run without exposing the response;
`--retry-partial` explicitly retries incomplete responses; repeated bars do not
make extra canonical rows.

For an aggregate progress report without requesting any data, use the same
command with `--report-only`. The report includes per-day requested/returned
bars, canonical rows, source-symbol coverage, prior-close/02:59 bar presence,
missing and empty groups, invalid results, and partial/pending batches.
Only permitted aggregate evidence should be published to LEARN_PROGRESS.md.
Bar presence does not by itself certify a complete quote/trade stream.

## Boundaries

Each target day retrieves the minute ending at the prior regular close,
previous after-hours, then the target overnight (beginning the preceding
calendar evening), premarket and regular session through its actual close.
Requests use dated millisecond bounds, M1, up to 20 symbols and the existing
PRE/RTH/ATH/OVN session enumeration verified against the Webull SDK and
[Webull historical FAQ](https://developer.webull.com/apis/docs/market-data-api/faq/).
Weekend and exchange holidays use the previous actual session; early closing
days use the published calendar. No current-day partial history is promoted
into a completed training day. Store preserves event and actual receipt clocks;
retrospective retrieval is not prospective availability evidence.

Historical quotes and dated public float are separate inputs. The historical
stock bar endpoint does not establish them. Retain the existing PR #106
authenticated snapshot/field-verification work; do not confuse today's
float with historical float or infer a missing-minute trade. Record gaps.
After the local pilot verifies bar coverage, continue with the smallest
remaining field and universe gap. No change to DECIDE, TRADE, trading
suspension, stock holding restrictions or mandatory risk controls.
