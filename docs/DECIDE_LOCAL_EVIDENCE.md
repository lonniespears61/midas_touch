# DECIDE local evidence — December 28, 2026

Status: RED. Input recovery and actual snapshot abstention audit executed; full decision-policy replay has not passed acceptance. No trades, broker calls, service changes or reserved outcome reads.

## Recovered components and data

Reused initial_decisions.decide and the existing Warren risk arithmetic. Existing quote_profit_discovery, multiday_stock_discovery, trade_pattern_research and forecast selectors remain available; no duplicate selector, probability engine or learning service was created. Prior WP2A/WP2B work establishes underlying OHLCV and exploratory directional results, not option profits. Prior PremarketResearch scanner reports use price/volume criteria different from current FMP admission and explicitly lack bid/ask quotes. Their bar-based results cannot be relabeled executable FMP net profit. OPRA acquisition manifests exist; no reserved payload was decoded.

The live local learning ledger has no pattern/profit tables; inspected forecasts use one-minute SPY directional profiles. No pattern/cost/eligibility manifest was present in the collector data directory. Existing Operations edits remain untouched in C:/Dev/midas-ops-recovery.

## Actual run

Command: `python -B -m research.decide_local_audit C:/Dev/midas_data/webull-evidence.sqlite3 C:/Dev/midas_data/decide-20261228 --start 2026-12-21T00:00:00.000000+00:00 --end 2026-12-25T00:00:00.000000+00:00`. Source opened SQLite read-only. Private derived outputs: summary.json and abstention-ledger.jsonl; no raw licensed payload committed.

| Session | Option snapshots | Field-screen passes | Pass optimistic one-contract risk bound | Modeled trading net | Simulated closing cash | True net |
|---|---:|---:|---:|---:|---:|---|
| 2026-12-21 | 320 | 0 | 0 | $0 | $500 | Unknown |
| 2026-12-22 | 36760 | 13642 | 1746 | $0 | $500 | Unknown |
| 2026-12-23 | 64140 | 22346 | 2941 | $0 | $500 | Unknown |
| 2026-12-24 | 34160 | 13582 | 968 | $0 | $500 | Unknown |

All ledger actions are NO TRADE, quantity zero, no modeled submission/fill and unknown net-profit probability. The planned $500 bank comes from INVESTMENT_RULES.md; it is a simulated initial condition, not the actual brokerage balance. This is an input-gate abstention audit, not a successful policy evaluation, independent holdout experiment, or evidence of profitability. Operating expenses are unknown and were not replaced by zero. No holdings were created, so HOLD/SELL/add/reduce/reallocation and realized returns have not been exercised.

Risk screening used zero fees ONLY as an optimistic lower-bound rejection test. Passing it does not authorize a trade or certify a fee model. Existing Warren reserves full option premium under min($10, 5% of equity) daily loss capacity and 20% per-trade exposure; at a fresh $500 bank this makes the initial risk capacity $10, not $100. No policy change was made.

Field rejections overlap: {"invalid_displayed_size": 58111, "invalid_quote_sides": 58120, "stale_quote": 82599}. Fresh screened exact-contract event gaps: median 127.994 seconds, maximum 2997.041 seconds. These are sampled-event gaps, not a complete market path. Some repeated/stale/zero-bid observations are unusable; no quotes were interpolated.

## Precise dependencies and correction handoff

- SPY options: independently verified displayed-size units, explicit versioned trade costs and broker exit cutoff, compatible current instrument/quantity-specific net-profit forecast with reliability, frozen rule and separate chronological evaluation scope. Webull reference https://developer.webull.com/apis/docs/reference/option-snapshot/ identifies best bid/ask but the retrieved response description does not establish size units; do not infer from futures documentation.
- Existing trade_opportunity_bridge._integer rejects provider multiplier string `100.0000000000`, although it is an exact integer. Audit recognizes that representation for FIELD SCREENING ONLY. ChatGPT-owned adapter needs a narrow integral-decimal correction with fractional/nonfinite rejection before eligible option replay. No raw source metadata was rewritten.
- FMP: no individual-stock snapshots in this run and no dated public-float/previous-close admission evidence. Earlier historical scanner is not current FMP eligibility.
- Multi-day stocks: no eligible stock quote path or admitted listing/corporate-action continuity in this run; specific overnight authority is still unresolved. Do not infer from SPY OHLCV.
- Net: no reconciled current cost model or operating allocation. Historical $20.59/month estimate is not a current verified invoice. No fabricated dollars or probabilities.

## All 26 DECIDE lessons — actual replay acceptance

| Lesson | Evidence / remaining requirement |
|---|---|
| 1 | BUY/HOLD/SELL/add/reduce alternatives unexercised; audit abstains. |
| 2 | Replacement probability and complete cost/risk sequence unavailable. |
| 3 | Existing probability-first selector recovered; compatible actual probabilities missing. |
| 4 | No threshold invented; reliability-aware forecast still needed. |
| 5 | Evidence-based duration tie-break remains unverified. |
| 6 | No forced trades for the $10 target. |
| 7 | Existing daily loss arithmetic reused; no profit-funded limit increase. |
| 8 | No quantity extrapolation; learned supported quantity missing. |
| 9 | Allocation and successive opportunity reevaluation await compatible forecasts. |
| 10 | Current relevant news/rumor context is not independently matched to these quote decisions. |
| 11 | Underlying directional forecasts were not substituted for instrument net profit. |
| 12 | No simulated holdings; incremental hold-versus-sell comparison untested. |
| 13 | No purchase-cost anchoring introduced; held-position replay pending. |
| 14 | Quality gaps and unknown reliability explicit; no invented confidence. |
| 15 | Historical frequency was not relabeled current probability. |
| 16 | No pending orders created; changed confirmed order state untested. |
| 17 | Entry timing and subsequent executable exit evidence pending. |
| 18 | Expiry identities screened; independently verified broker cutoff missing. |
| 19 | Every inspected snapshot has a preserved abstention; missed-profit outcomes unresolved. |
| 20 | Timestamped snapshots screened chronologically; continuous eligible opportunity comparison pending. |
| 21 | No modeled fill occurred; post-fill state reevaluation untested. |
| 22 | Planned $500 bank and existing Warren limits reused. |
| 23 | Growth arithmetic retained but not exercised because no fills. |
| 24 | Declining-bank arithmetic retained but not exercised because no fills. |
| 25 | Three-type shared-bank acceptance pending; stock quote/admission evidence absent. |
| 26 | Replay cash explicit; no actual balance, unsettled funds or commitments inferred. |

Next: resolve the narrow quote adapter correction and independently verified scope/cost/cutoff inputs, then connect existing discovery and frozen current forecasts to offline Joe replay. Do not activate TRADE or LEARN. Until then a full profit-policy result is blocked; these zero-trade figures must not be presented as completed DECIDE.
