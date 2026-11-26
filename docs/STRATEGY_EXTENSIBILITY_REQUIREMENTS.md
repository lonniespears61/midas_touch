# Strategy extensibility requirements
Owner approved November 26, 2026. Governs future design and implementation alongside MASTER_PROJECT_PLAN.md and OPTIONS_STRATEGY_RESEARCH.md. WP2D.3 remains active.

## Mandatory design constraints
- Model a strategy position as a collection of one or more option legs. A single long call or put is a one-leg strategy, not a separate architectural category.
- Represent contract identity, signed side, ratio/quantity, multiplier, expiry, strike, call/put, exercise/settlement characteristics and currency explicitly. Preserve strategy/position identity and individual leg identity.
- Separate strategy definitions and eligibility from market forecasts, pricing, risk authorization, order execution and evaluation. Add strategies through registered definitions or modules implementing stable interfaces, not duplicated agent pipelines.
- Carnac provides strategy-independent market forecasts and uncertainty, with room for distribution, range, volatility and horizon information. Joe selects among approved eligible strategies, including no action.
- Pi owns shared deterministic leg/portfolio payoff, valuation, cash flow and cost calculations. Separate expiration payoff from interim valuation and executable quotes/fills; preserve versions, inputs and units. Do not assume leg-level maximum losses sum to portfolio maximum loss.
- Warren evaluates aggregate strategy and account risk including collateral, assignment, exercise, liquidity and partial-fill exposures. Unknown or unsupported capabilities fail closed.
- Barry uses broker adapters with explicit capability checks for atomic multi-leg orders and lifecycle events. Never emulate atomic orders by separately submitting legs without separately approved controls. Felix reconciles order and fill identities, partial quantities, fees and resulting positions.
- Ben evaluates all strategies through common true-net accounting and outcome interfaces, retaining strategy and formula versions, opportunity IDs and all costs. Preserve historical single-leg records through compatible versioned schemas or explicit tested migrations.
- Keep implementation local-first. Do not add services, dependencies, or speculative abstraction layers without demonstrated need.

## Acceptance criteria for relevant future packages
Before accepting changes to prediction, decision, risk, options economics, position persistence, or execution interfaces, review compatibility with single-leg positions, two-leg debit/credit spreads, long straddles/strangles and four-leg iron condors/butterflies. Include inexpensive synthetic contract/position fixtures where applicable. Demonstrate that a new strategy definition can be added without changing unrelated agents or replacing core position/order schemas. Existing behavior must remain covered by regression tests. Document remaining broker constraints and intentional compatibility differences. Do not activate unsupported strategies or make live broker calls merely for architecture testing.

## Timing and scope
Apply these constraints incrementally when touching the relevant components. Before broad implementation in the Cronkite/Jones, Carnac and Joe packages, audit existing interfaces and identify any necessary migration early. No premature implementation of every strategy, no interruption of WP2D.3, no new spending and no live-trading authorization. Existing code has not yet been comprehensively audited against these requirements; architectural compatibility must be demonstrated, not assumed.
