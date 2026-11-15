# Midas Touch — Architecture

Status: working design, decisions agreed 2026-11-15. This document describes intended behavior, not proof of implementation.

## Mission and scope
Build a modular, auditable, predictive investment research and paper-trading system. Initial trading focus: SPY zero-day-to-expiration (0DTE) options. Longer-term goal: monitor existing stocks/ETFs and potentially recommend and automate portfolio trades, only after testing and explicit authorization. Portfolio strategies and 0DTE options strategies remain separate, with combined risk oversight.

## Agent responsibilities
- **01 Cronkite — News and Rumor Gatherer:** Detect and relay potentially market-relevant reports quickly, including single-source/viral rumors. Label credibility separately from relevance. No price forecast or trade decisions.
- **02 Mr. Jones — Market and Portfolio Surveillance:** Continuously observe market prices, options, volatility, movement, and existing portfolio exposures. Provide market data to Trader Joe; no forecasting role.
- **03 Warren — Independent Risk Manager:** Approve or veto proposed orders against explicit risk limits. Initial paper account $500; single proposed trade cost including fees must not exceed 20% of current equity, and total commitments must remain within equity.
- **04 Carnac — Predictive Analyst:** Given Cronkite's alert, forecast whether market impact is likely, direction, approximate magnitude, and timing window; communicate prediction to Trader Joe. No requirement to talk directly to Mr. Jones or evaluate entry prices.
- **05 Trader Joe — Trade Manager:** Combine Carnac's prediction with Mr. Jones's market/option data; determine whether an opportunity remains after spreads, fees, time decay, and uncertainty; propose trade or no trade; manage positions and exit decisions.
- **06 Barry — Paper Execution:** Execute only risk-approved paper orders; return fills/status; prevent duplicates and reconcile order state.
- **07 News Boy — Notifications.**
- **08 Sherlock — Intelligence Investigator:** Investigate disputed claims when useful; do not delay initial Cronkite alerts awaiting corroboration.
- **12 Ben — Performance Auditor:** Review predictions, decisions, fills, outcomes, and process quality.
- **13 Ops — Operations Manager.**
- **14 Mike/Michael — Managing Director and primary user liaison.**

## Communication flow
1. Cronkite → Carnac: concise neutral event alert, source link, detection timestamp, and enough context to identify the claim.
2. Carnac → Trader Joe: impact/no impact, direction, approximate magnitude, timing, and uncertainty.
3. Mr. Jones → Trader Joe: current market, options, and relevant portfolio information; monitoring runs independently and continuously.
4. Trader Joe → Warren: proposed order and risk details.
5. Warren → Trader Joe: approve or veto.
6. Trader Joe → Barry: approved paper execution instruction.
7. Barry → Trader Joe: order/fill result.
8. Ben audits the relevant predictions, decisions, and trade outcomes.

**Carnac and Mr. Jones do not need a direct communication link.** Trader Joe is responsible for determining whether a forecast still offers a tradable opportunity.

## Data minimization
Guiding principle: **Process relevant information; persist as little as possible.**
- Prefer source URLs and compact metadata over downloaded articles, large company databases, or duplicated market feeds.
- Cronkite passes a minimal factual description of a report, source link, and detection timestamp; retain a small claim snapshot only when needed to reconstruct a decision if the source changes or disappears.
- Temporary low-value material may be discarded.
- **Testing mode:** retain links/references, prediction/decision timestamps, and paper-trade results sufficient for point-in-time evaluation.
- **Live mode (future):** reduce unnecessary news-reference retention; preserve necessary order, transaction, risk, and audit records.
- Retention durations remain **undecided** until real data volume is observed; configurable cleanup.
- No live brokerage trading is authorized by this design.

## Build priority
1. Cronkite's working information-collection and lean alert pipeline.
2. Mr. Jones's independent market-data interface.
3. Carnac forecasts and Trader Joe's evaluation flow.
4. Warren-controlled paper execution and Ben's performance review.
5. Historical point-in-time testing before considering live trading.

See [PENDING_NOTES.md](PENDING_NOTES.md) for unresolved decisions and deferred work.
