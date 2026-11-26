# Options strategy research requirements
Owner approved November 26, 2026. Supplemental requirements to MASTER_PROJECT_PLAN.md. Research backlog only; WP2D.3 remains the active package.

## Candidate strategies
1. Long calls and puts.
2. Bull call and bear put debit spreads.
3. Bull put and bear call credit spreads.
4. Long straddles and strangles.
5. Iron condors, iron butterflies and long butterfly spreads.

Inventory other established defined-risk 0DTE strategies as research warrants. Exclude undefined-risk strategies initially. These are research priorities, not approved trading rules.

## Shared capabilities
- Carnac: forecast direction, magnitude, duration, price distribution/range, volatility and uncertainty.
- Pi: shared contract/leg mathematics, net debit or credit, expiration payoff, breakevens, maximum theoretical gain/loss, scenario valuation before expiration, probability and expected net return where calibrated evidence permits.
- Joe: compare eligible strategies, liquidity, capital, costs and no-trade alternative.
- Warren: combined exposure, assignment/exercise, expiration, partial-fill and liquidity risk; enforce approved limits.
- Felix: reconcile all legs, costs and position records.
- Barry: verify broker support for atomic multi-leg paper orders, closing and confirmations before use.
- Ben: compare incremental value, drawdown, tail losses, true net returns and robustness using matched opportunities and chronological unseen data.

## Evidence and constraints
Use free published research and established educational sources, including OIC strategy library (https://www.optionseducation.org/strategies/all-strategies-en) and Cboe 0DTE resources (https://www.cboe.com/tradable-products/0dte/). Verify original sources, evidence quality, attribution and applicable terms. Distinguish actual trades from simulations and premium returns from returns on capital at risk. Record all trials; avoid selection bias. Do not infer options profits from underlying price movement alone.

Verify Webull paper multi-leg support, quote freshness, fees, margin/collateral and operational controls. SPY assignment and exercise risk must be addressed even for defined-risk spreads. Preserve paper-only and no-exercise policy, with approved pre-expiry exits; theoretical payoff limits do not guarantee realized losses. Prefer shared local Python implementation over separate strategy systems. Include infrastructure and transaction costs in the $10/day initial net objective. No new purchases, implementation or strategy activation authorized by this registration. Review at the appropriate research milestone before advancing to implementation.
