# WP2D — Pythagoras (Pi)
Owner-approved direction, November 25, 2026.

## Mission
Provide a single authoritative mathematical and statistical foundation for Midas. Pythagoras (nickname Pi) is primarily a deterministic Python computational agent, not an additional LLM process. Extend midas_core rather than introduce a competing mathematical implementation.

## Boundaries
Jones owns market observations and data provenance; Cronkite owns news intelligence. Pi owns formula implementations and statistical computations, including technical measurements, volatility, magnitude, duration, reversal probability models, option sensitivity/pricing models and shared economic calculations. Carnac owns predictive interpretation and forecast issuance; Joe owns trading decisions and position management; Warren owns risk authorization; Felix owns transaction records; Ben owns independent outcome evaluation and recommends rule improvements. Pi does not issue trade orders, approve risks, change active strategy rules or independently define success. Ben can request alternative calculations without automatically activating them.

## Design principles
- Calculate once and reuse when inputs, availability cutoff, parameters and formula version are identical. Cache only when justified by measured cost; invalidate on relevant changes. No mandatory separate service or LLM call.
- Mathematical errors are defects in formulas, implementations, inputs or assumptions exposed by validation. Test against independent reference cases and invariants; do not routinely recalculate identical results in every agent.
- Keep model validity distinct from implementation correctness. Ben evaluates predictive and net financial value using recorded inputs, outputs and combinations.
- Record units, formula/model version, observation time, earliest availability, input identity, assumptions and missing-data status. No future leakage or fabricated values. Keep forecast history immutable.
- Research ideas first, independently implement when practical, attribute sources and comply with licenses and data terms. No new purchases without owner approval.

## Immediate stage WP2D.1 — Mathematical inventory
Inspect existing mathematical functions in midas_core, Jones, Carnac, Joe, Warren, Felix, Ben and historical research. Identify duplicate formulas, conflicting units or definitions, ownership and consumers. Map existing tested functions to a shared interface proposal. Do not move code or alter active trading behavior yet. Report what can be retained, what needs independent verification and what needs development. Preserve local changes; use GitHub as durable documentation. Stop for management review.

## Subsequent proposed stage WP2D.2
Develop the small evidence-driven set of meaningful movement, time-of-day volatility, magnitude, duration and reversal measurements from WP2C, using the recovered 90-session SPY archive and a frozen research protocol. All existing dates are exploratory. Share outputs with future Carnac, Joe and Ben implementations; no options-profit claims from underlying bars. Verify directly relevant sources and maintain a trial ledger. Later stages will address shared option mathematics, cost and risk computations as evidence and quotes permit.

This document amends the WP2D scope in the master plan and independent review. Existing implementation boundaries must be reconciled before changes. No application code changes or trading authorization are implied.
