# Pi — profit-oriented trade opportunity research

Owner direction December 23, 2026: research profitable buy/sell opportunities and evaluate the eventual authorized execution using actual Webull paper orders. One-minute collection and the current directional learning experiment remain inputs, not the trading objective. This increment is read-only, not paper operation authorization.

## Research interface

`midas_core.trade_opportunity.assess` accepts an independently verified exact same-day standard SPY option quote or admitted US stock/ETF quote, a bounded collection of verified chronological quote pairs, an explicit candidate holding horizon (supported horizons longer than one minute), broker-verified exit cutoff, versioned round-trip cost estimate, requested quantity and minimum evidence support. The authorized common read interface must supply actual quote event/receipt time, zero delay, positive bid/ask and displayed sizes in contracts for options or shares for stocks/ETFs, exact instrument identity and provenance. Do not infer timestamps or size units, substitute underlying prices, use midpoint as an execution price, or transfer evidence between exact contracts. The five-second freshness limit is reused from the existing order quote guard. The research interface does not independently authenticate the upstream source.

The initial conservative empirical comparison uses earlier quote pairs for the identical instrument, feed, provenance, session kind, elapsed horizon and entry bid/ask, with sufficient displayed entry and exit size. Both observations must have been available before the decision. Duplicate pairs count once and overlapping windows do not count as additional support. Conflicting identities are rejected. No retrospective order or fill is created. The proposed entry ask and exit target are a time-based research candidate, not guaranteed execution or an approved exit rule.

Net estimate for each eligible pair:

    (observed exit bid - observed entry ask) × quantity × verified multiplier
    - estimated round-trip fees - estimated additional slippage
    - explicit estimated operating allocation

The spread is already included in the bid/ask difference; do not subtract it again. Actual daily operating cost is reconciled and allocated once in Ben's existing financial reporting, not counted twice. Estimates are not actual fills, charges, or realized net profit.

The assessment returns a deterministic proposal ID, exact instrument, as-of quote evidence, sample pair IDs, quantity, entry ask limit, candidate exit time and verified cutoff, estimated break-even bid, empirical fraction of profitable observations, expected estimated net, average positive/negative net and worst observed net, purchase exposure and estimated full-purchase loss with costs (legacy premium fields remain for options). A positive sample mean is only a research screen. The sample fraction is descriptive, not a calibrated probability, and nonoverlap alone does not establish independence. No method is selected; no authority is granted. A target outside the cutoff, insufficient size/support or nonpositive mean returns explicit no-trade or insufficient-data status. Unknown costs are not assumed to be zero.

## Shared equity and option assessment (v2)

The same assessment and USD cost arithmetic serve admitted stocks, ETFs and same-day SPY options. EquityInstrument requires an independently verified listing/share-class identity and category; the ticker alone is not sufficient. Equities use a multiplier of one and whole-share quantities, options a verified standard multiplier of 100 and contract quantities. No training transfer across listings, instruments or asset types. Prior-session equity observations are eligible only within the same verified session kind; each quote pair stays within one verified session. The provider adapter must establish stable security identity and reconcile corporate actions, raw quote units and current authorized inventory before use.

Premarket and after-hours stock/ETF research requires an explicit provider-verified extended session policy from the existing equity calendar; no implicit extended session or overnight position assumption. Quote targets must precede the supplied verified exit cutoff. Qualifying low-float stock admission remains the existing collector/scanner responsibility (price strictly below $4, float at most one million, at least 20% increase from previous regular close); Pi does not invent eligibility. No equity order authority or extended-hours execution approval is granted by this research change. Existing option execution remains subject to its independent controls.

All assessments expose common instrument type, quantity unit, USD purchase exposure, estimated net profit and empirical profitable fraction. These can be compared as research evidence with support, exposure, horizon and uncertainty visible; they are not an automatic selection or risk-approved order. Stock/ETF sides are buy/sell; options buy-to-open/sell-to-close. No shorts, margin, exercises or broker access added.

## Integration and evidence still required

- Obtain verified exact instrument quote-pair history from the authorized local common data interface, including current and historical displayed size units, provider event/receipt time, delay and session coverage. Strict same-instrument and same-entry-price matching may be sparse, particularly for 0DTE; report insufficient support, do not invent it. The exact elapsed horizon is not a rounded minute endpoint or arbitrary substituted observation.
- Freeze candidate criteria and sample boundaries, persist proposals with the existing observation/evaluation lineage and grade independently against subsequent quotes; assess coverage, sensitivity, calibration, out-of-sample and stress performance. Any pooling across instruments or broader feature matching requires an explicitly evaluated and approved method.
- Connect research output through Joe's existing trusted decision/risk/clerical path only after verification and owner-approved strategy/supervised paper release. Do not pass this dictionary directly to an order executor. Joe must independently verify account, remaining risk, fresh executable quote, approved position sizing, expiry/close policy and all safety gates. The daily loss limit and $10 daily true-net objective are not permission to trade or guaranteed stop-loss execution.
- Ben must reconcile actual Webull paper fills and expenses using existing order and accounting journals. Report no-trade and rejected opportunities, modeled quote outcomes separately from broker-simulated paper fills, and no live-trading claims. No new broker requests or storage system introduced by this module.

Synthetic regression verifies stock/ETF share sizing, comparable USD estimates, listing isolation, verified extended-session handling, cost math, no profitable label from direction alone, exact identity and provenance, freshness, no future evidence, support and size, nonoverlap and cutoff. Actual deployment, predictive performance and execution readiness remain RED.
