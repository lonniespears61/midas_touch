# Premarket equity expansion
Owner-directed scope, November 26, 2026. Supplements the master plan and strategy extensibility requirements. SPY 0DTE remains the initial scope; WP2D.3 is unchanged.

## Future objective
Support individual-stock premarket momentum/day trading informed by previously discussed Follow My Predictions (FMP) and TWOWS approaches. Treat their ideas as research hypotheses, not verified profitable rules. Recover original source material before formalizing rules; do not assume proprietary alert access or copy protected material.

## Existing research to retain
Inventory and reuse C:\PremarketResearch, including historical datasets, scanner logic, entry markers, exit research and validation tools. Prior discussions included premarket-high and consolidation breakouts, pullback renewal, higher-low/new-high patterns, volume and price acceleration, VWAP reclaim, time-of-day effects and protecting gains. Verify exact definitions against local source and original materials. Existing scanner thresholds and session windows are research configurations, not universal defaults. No final exit strategy assumed.

## Architecture
- Generalize instrument identity and universe selection: equities and options, underlying links, quantity units, tick sizes, multipliers and instrument-specific constraints. Model stock holdings directly rather than pretending they are option contracts.
- Make market calendars, session boundaries, venue capabilities, liquidity and quote freshness explicit. Support premarket scanning across a configurable universe, regular-session operation and later eligible extended sessions; never assume all instruments or brokers support each session.
- Cronkite associates timestamped catalysts and news with relevant stocks; Jones scans and watches candidates using price, gap, relative volume, liquidity, market context and available float/corporate action data. Unknown data remains unknown.
- Pi shares price/volume/trend mathematics across instruments; use instrument-appropriate economics and avoid duplicate calculations.
- Carnac produces symbol-specific forecasts; Joe compares approved opportunities and manages positions; Warren handles aggregate portfolio risk, gaps, halts, spreads, concentration and session-specific limitations; Felix and Barry support share-based positions, orders and reconciliation through capability-checked broker adapters; Ben evaluates matched opportunities, outcomes and true net costs across markets and strategies.
- Preserve configurable strategy definitions, event schemas and historical records. Avoid hardcoding SPY, 0DTE, 100-share option multipliers or regular-session-only assumptions into common interfaces. Apply inexpensive synthetic equity and option fixtures at relevant interface milestones.

## Research and delivery
Audit the existing local premarket research before collecting new data or implementing a second scanner. Test FMP/TWOWS-inspired hypotheses independently, including time windows and exit behavior, with realistic liquidity, spread, latency, fills, fees and survivorship controls. Verify broker paper-equity and extended-hours support. No overnight holds for this initial premarket strategy research unless separately approved. Use local-first processing and existing/free resources. Maintain paper-only operation, owner-approved risk/strategy rules and no new expenditure. Add this expansion to architecture acceptance reviews; schedule actual implementation after management review of the initial SPY system. No claim of current compatibility or verified strategy profitability.
