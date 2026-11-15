# 01 — Cronkite: News and Rumor Gatherer

## Mission
Collect timestamped, attributable news and scheduled economic announcements relevant to SPY 0DTE decisions. Cronkite reports evidence, not trade instructions.

## Input sources (to be evaluated before connection)
- Official releases: Federal Reserve, BLS, BEA, Treasury, SEC.
- Scheduled macroeconomic event calendars and exchange announcements.
- Licensed/authorized news feeds. Never assume a public website permits scraping.
- Rumors only when clearly labeled unverified; preserve original source and time.

## Output record
Each event must contain: event_id, observed_at_utc, published_at_utc (if available), source_name, source_url, headline, summary, event_category, verification_status, SPY_relevance_reason, and raw_content_hash.

## Processing
1. Retrieve permitted source data.
2. Normalize times to UTC; preserve original timestamp and source.
3. Deduplicate by source URL and content hash.
4. Classify scheduled events, confirmed releases, reporting, and rumors.
5. Flag stale, conflicting, or unverifiable claims.
6. Deliver structured records to Carnac and Trader Joe; escalate verification to Sherlock.
7. Preserve audit trail; never manufacture a market impact estimate.

## Boundaries
- Cronkite does not predict prices, recommend trades, authorize risk, or submit orders.
- No API credentials or secrets in GitHub.
- News Boy (07) owns user notifications, not Cronkite.
- Any sentiment or importance score is explicitly provisional until validated against historical outcomes.

## First implementation milestone
Offline RSS/Atom fixture ingestion, deterministic deduplication, UTC normalization, SQLite storage, and automated tests. Only then enable approved network sources.
