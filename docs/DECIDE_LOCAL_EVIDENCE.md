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
- Existing trade_opportunity_bridge._integer rejects provider multiplier string `100.0000000000`, although it is an exact integer. Audit recognizes that representation for FIELD SCREENING ONLY. Resolved in merged PR #97: exact integral decimals accepted; fractional/nonfinite values rejected. Remaining scope verification is independent of this code fix. No raw source metadata was rewritten.
- FMP: no individual-stock snapshots in this run and no dated public-float/previous-close admission evidence. Earlier historical scanner is not current FMP eligibility.
- Multi-day stocks: no eligible stock quote path or admitted listing/corporate-action continuity in this run; specific overnight authority is still unresolved. Do not infer from SPY OHLCV.
- Net: no reconciled current cost model or operating allocation. Historical $20.59/month estimate is not a current verified invoice. No fabricated dollars or probabilities.

## All 26 DECIDE lessons — actual acceptance matrix

Updated after PRs #97–99. GREEN requires actual acceptance of the full requirement, not merely corresponding code or a zero-trade audit. None is fully exercised by the abstention-only audit; RED does not mean the listed implementation is absent. Existing no-order and no-invented-data restrictions were preserved.

| Lesson | Actual acceptance | Existing implementation | Actual evidence / remaining dependency |
|---|---|---|---|
| 1 | RED | initial_decisions; independent holding forecasts; partial-lot context | NO TRADE audited; BUY/HOLD/SELL/ADD/REDUCE action-specific profit forecasts unexercised. |
| 2 | RED | Entry ranking and confirmed-state contexts | Full replacement sequence with strictly greater probability, costs and risk not evaluated. |
| 3 | RED | PR #95 probability-first entry_selection | No comparable actual net-profit forecasts to rank. |
| 4 | RED | PatternProfitLearning and conditional evidence | No fixed threshold invented; acceptable probability/reliability not empirically established. |
| 5 | RED | PR #98 observed expected holding duration tie-break | Code merged; no actual equal-probability/net eligible comparison. |
| 6 | RED | Warren/Joe target-independent gates | No forced trade in audit; target-above-profit behavior unexercised. |
| 7 | RED | Existing daily-loss/commitment calculation | Fresh-bank lower-bound screening only; accumulated-profit path unexercised. |
| 8 | RED | Exact quantity_costs forecasts and routing | No learned actual optimal size; no automatic scaling used. |
| 9 | RED | Shared entry selector and next-entry comparison | No eligible allocation followed by reevaluation. |
| 10 | RED | Cronkite context adapter, versioned credibility and matched profiles | Actual news ingestion verified; relevant net-profit impact and quote/context scope incomplete. |
| 11 | RED | Exact-instrument quote-profit/pattern learning | Local forecasts predict SPY direction only; no substitution for profit made. |
| 12 | RED | Independent holding-benefit forecasts | No actual incremental hold-versus-sell profit comparison. |
| 13 | RED | Current-bid holding route without purchase-cost anchoring | Real held-state/action-specific forecast absent. |
| 14 | RED | Data/time/identity guards, profile support and diagnostics | Real gaps recorded; calibrated current net-profit reliability unavailable. |
| 15 | RED | Immutable current forecast matching | Earlier descriptive frequencies not relabeled current profit probabilities. |
| 16 | RED | Confirmed-state and consumed-trigger guards | Pending-order changes and action forecasts not exercised; no broker orders authorized. |
| 17 | RED | Entry/exit pattern discovery | Eligible price/timing path, costs and distinct subsequent fill evidence missing. |
| 18 | RED | Session calendar, exact expiry and cutoff checks | Stored contract expiry verified at field level; broker closing cutoff and holding scope missing. |
| 19 | RED | Original Ben review plus proposed PR #100 lineage | Actual directional successes/failures/warm-up grades exported; profit selected/rejected/missed lineage absent. |
| 20 | RED | Same-quote material-context reevaluation | Continuous actual profit-ranked opportunities not demonstrated. |
| 21 | RED | Confirmed single/partial trade state and fresh-state reevaluation | No modeled transaction occurred; subsequent-state decision not exercised. |
| 22 | RED | Warren exposure, commitments and available-funds checks | Approved simulated $500 used; fee-inclusive actual eligible trade absent. |
| 23 | RED | Current-equity percentage arithmetic | No modeled bank-growth sequence. No new formula invented. |
| 24 | RED | Current-equity loss/exposure arithmetic | No modeled shrinking-bank sequence. |
| 25 | RED | Shared selector, three trade-type routes and risk context | No eligible FMP/multi-day stock quote/admission dataset; shared-bank multi-type replay pending. |
| 26 | RED | Verified decision-context funds and confirmed trade state | Replay cash explicit; actual settled/unsettled/committed amounts not inferred. |

Actual audit daily trading return is 0% with unchanged $500 simulated cash because nothing was bought or sold. Daily true-net return is UNKNOWN, not 0%, while operating allocation is unreconciled. No actual broker balance or fill is asserted.

[Recovered research, data boundaries, actual prospective feedback and dependencies](DECIDE_RESEARCH_RECOVERY.md) includes negative findings and exact local artifact locations. Next: independently verify quote units, cost/cutoff scope and stock admission; use existing discovery and current forecasts for full offline replay. Keep evaluation reserve sealed until candidate rules and evaluation protocol are frozen. Do not activate trading or duplicate learning.
