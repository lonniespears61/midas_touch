# Approved SPY market retention policy

Effective 2026-12-05. Paper-only operation remains unchanged.

- Jones collects SPY one-minute OHLCV and raw option prices by contract (expiration, strike, call/put, bid, ask, last, volume, source timestamp), independently of trade activity. Initial scope: all available same-day expiration calls and puts during regular equity trading hours, subject to existing entitlement and API limits. Record coverage and missing fields explicitly.
- Maximum rolling retention: six calendar months, including backups. Preserve Ben's validated aggregate findings and approved rules, not expired raw records. Estimated allocation 10 GB; monitor actual usage.
- Pi calculates Greeks and other derived metrics only when requested. Ben evaluates theta, strike selection, prediction and execution outcomes without treating premium changes as pure theta. Carnac uses validated findings; Felix accounts for actual costs.
- Webull is primary. Prefer bulk requests and reuse existing feeds. On restart detect missing expected market minutes and attempt Webull historical recovery; never substitute OHLC for bid/ask or fabricate quotes. Mark unresolved gaps and exclude affected evaluations. No Databento recovery or new expenditure without explicit approval.
- BOAZ cloud recovery is conditional on verified coverage, owner authorization and provider licensing. Do not assume availability.

## Operational acceptance
Implement independent collection, durable deduplication, retention enforcement and gap tracking; test restart and expiry boundaries. Verify expired-contract and historical bid/ask retrieval using existing local Webull credentials. Verify BOAZ access and rights before integration. Demonstrate a complete regular session and outage recovery, with explicit gaps where recovery is impossible. Policy approval does not imply operational acceptance.
