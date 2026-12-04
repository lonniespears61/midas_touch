# WP2A · SPY one-minute data recovery

**Completed November 24, 2026.** The existing Databento archive yielded 42,774 unique SPY one-minute OHLCV bars across all 90 exchange sessions from March 19 through July 28, 2026. Every regular-session minute is present. Every date also has premarket and after-hours observations, with substantial gaps in both windows. The licensed bars and detailed gap inventory are stored locally.

## Pilot and full recovery

March 19 was selected before the full scan as the first ordinary full session in the archive. The pilot export passed timestamp, mapping, uniqueness, price-range and volume checks. Its 09:30 ET open, high and low matched the existing stock-day evidence CSV. Only then was the full archive processed. The full export reproduced every pilot field and row.

| Eastern time window (end exclusive) | Pilot observed / expected | 90 sessions observed / expected | Missing minutes across 90 sessions |
|---|---:|---:|---:|
| Premarket, 04:00–09:30 | 172 / 330 | 5,755 / 29,700 | 23,945 |
| Regular, 09:30–16:00 | 390 / 390 | 35,100 / 35,100 | 0 |
| After-hours, 16:00–20:00 | 26 / 240 | 1,919 / 21,600 | 19,681 |

The pilot had 158 absent premarket minutes and 214 absent after-hours minutes. These counts use wall-clock minute slots. Databento can omit intervals without qualifying trades. The archive alone cannot establish the reason for each gap or market-wide trading activity during it. The export retains observed bars only. Zero recovered SPY bars fell outside the three windows. The 90 dates matched both the existing SPY evidence file and the weekday exchange calendar excluding April 3, May 25, June 19 and July 3. All dates in the interval had a normal regular-session close. [Databento OHLCV semantics](https://databento.com/docs/schemas/ohlcv) · [NYSE calendar](https://www.nyse.com/markets/hours-calendars)

## Provenance and verification

- **Source integrity.** Input was the local file under `C:\PremarketResearch\data\raw\EQUS.MINI\ohlcv-1m\2026-03-19_2026-07-29.dbn.zst`. Its SHA-256 matched the original download manifest, `1273ff11d445f38f5b2bacd84b9711f17a10b675fbebf58a5b7ec09116c804ec`. The July 29 archive boundary is exclusive.
- **Reader.** WP1 identified a policy block on the native Databento Python module. A pilot using the installed Node Zstandard interface returned zero records and was discarded. The working alternative used the existing PremarketResearch Python environment, Zstandard 0.25.0 with cross-frame streaming, and NumPy 2.5.1. It read the DBN v1 metadata, checked the dataset and one-minute schema, and consumed fixed-width little-endian 56-byte records. All 103,628,259 records had the expected length and OHLCV-1m type (0x21), with zero trailing bytes. Prices were decoded from signed integers in billionths, volume as an unsigned integer. Windows security settings stayed in effect throughout. [Databento DBN record definitions](https://github.com/databento/dbn/blob/main/rust/dbn/src/record.rs)
- **Identity and values.** The saved interval mapping under `data\database\symbology\EQUS.MINI\` assigned SPY uniquely to instrument 15144 for the full date range. Every exported record matched that ID, date interval and publisher ID 95. Every price was positive, open and close fell within the low/high range, and volume was positive. The 09:30 opening price and first regular high and low matched `reports\research_phase_1\evidence_v1\evidence_report.csv` for all 90 dates. This cross-check uses a separate prior transformation of the same feed.
- **Time and duplicates.** DBN event time marks the start of the bar in UTC nanoseconds. All SPY timestamps landed on exact minutes, with zero duplicate instrument/minute pairs. Output was sorted chronologically. A separate CSV readback verified strict ordering, equivalence of UTC and offset-bearing Eastern timestamps, and an exact 60 seconds between each start and end. Eastern time was converted using `America/New_York`.
- **Earliest use in replay.** A 09:30 ET row covers [09:30, 09:31). Its completed OHLCV may first enter a decision at 09:31 ET or later. Use `bar_end_utc` as the earliest eligibility time. Historical publication, delivery latency and later corrections are unknown. The two explicitly named UTC columns require an explicit mapping for the current Midas CSV loader. These are underlying trade aggregates. Option prices, quotes and executable fills require separate evidence.

## Local outputs

All files are in `C:\PremarketResearch\data\processed\WP2A_SPY_20261124\`, outside the Git checkout.

| File | Contents |
|---|---|
| `SPY_pilot.csv` | March 19 pilot, 588 rows plus header |
| `SPY_all.csv` | Full chronological export, 42,774 rows plus header, 6,722,368 bytes. SHA-256 `2fa95ca16a08e68491800235a95a075717cdb98da78a23f63695510820f03f25` |
| `coverage_pilot.csv`, `coverage_all.csv` | Per-date counts of observed bars and missing minutes by window |
| `missing_intervals_et.csv` | Each contiguous gap by date and session, with inclusive start, exclusive end and duration in minutes ET |

The bar CSVs contain `bar_start_utc, bar_end_utc, bar_start_et, symbol, instrument_id, session, open, high, low, close, volume`. The pilot is a subset of the full export and should not be appended to it.

**Cost and scope.** Additional data acquisition and software spend was $0. The recovery used local disk, existing software and CPU time. Electricity and attributable Codex usage were not separately metered. Work was based on the [master plan](MASTER_PROJECT_PLAN.md) and inventory (internal project record) at GitHub main revision `0d8cfc4`. WP2A ended with validated data recovery.
