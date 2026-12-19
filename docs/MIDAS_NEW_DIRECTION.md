# MIDAS — New direction
Design discussion record | December 18, 2026 | No implementation authorization or timeline

## Objective and approach
Consistent cumulative net profit after all costs. Treat this as a new plan, not an extension of the former architecture. Determine requirements first; reuse existing code, data and services only where they meet those requirements. Preserve all approved safety, spending and activation restrictions. Paper first; no live orders or operational restart authorized by this document.

## 1. Trading machine — first priority
Provide the online tools, broker connectivity, market data and order lifecycle needed to trade stocks and options expiring today (0DTE) or the next trading day (1DTE), and monitor held positions. Execute authorized buy/sell/hold instructions independently of the source of the decision. Verify positions, order status, fills, available funds, data freshness, risk and costs. Webull PaperTrade remains the only authorized execution environment; instrument expansion is a design goal, not permission to trade beyond current approved scope.
Keep essential failure detection, safe handling of missing/invalid data and existing required notifications; reuse existing monitoring where practical. Limit new monitoring development on the first pass. Comprehensive operational monitoring and recovery are later live-readiness work, not grounds for weakening existing safeguards.

## 2. Probability engine — mathematics first
Two distinct inputs:
- Historical and current known market transactions and price history: derive mathematical patterns and baseline probabilities first, without requiring news or conventional trading assumptions.
- Knowledge system: add new knowledge, initially news and subsequently learned relationships, deviations and discoveries. Determine how each piece of knowledge affects the baseline probability, including direction and magnitude of any change. No adjustment is required when evidence does not support one.

Forecast output: what is likely to happen (up/down/unchanged, or abstain when insufficient information), when, how much and the estimated probability. Probability is the operational confidence measure; no extra confidence score required for the first pass. Retain evidence, counts, forecast windows and model versions for learning; historical frequency is an estimate, not a guarantee. Predictions must be sufficiently actionable to identify how to trade, but do not need to calculate the trade's monetary payout.

## 3. Decision engine
Use the forecast and actual available instruments, quotes, costs, capital and approved risk rules to identify an executable buy, sell, hold or no-trade decision. If the forecast is right, the proposed trade should have a positive net payoff after costs under the forecast conditions. If wrong, evaluate the possible loss and whether it can be afforded. Compare probability-weighted gains and losses after costs. A correct market prediction without a viable profitable trade is not an obligation to trade. Execution and pricing uncertainties must be accounted for. No trade may bypass independent risk approval.

## 4. Adaptive learning and knowledge feedback
Evaluate every prediction, including no-trade predictions, against subsequent market outcomes; compare today's observed behavior with historical patterns. Begin with apparent patterns and provisional probabilities; learn through ongoing observation and paper experiments rather than requiring certainty before exploration. Preserve as-of information and avoid hindsight. Investigate a pattern's failure: what changed, what clues accompanied the change, whether the pattern was incomplete or wrong all along. Retain failures and explanations as new knowledge rather than simply erasing old patterns. Update probabilities as evidence accumulates, keeping baseline and knowledge-adjusted predictions for comparison. Distinguish exploratory hypotheses from validated knowledge; changes to operational strategies remain subject to existing approvals.
Feedback: historical/current market data + knowledge system -> probability engine -> decision engine -> trading machine. All forecasts and actual market outcomes (including no trade), along with paper execution outcomes, feed adaptive learning -> knowledge system -> probability engine. Historical data also grows continuously.

## 5. Illustrative decision — $500 bank, 90% estimated probability
The probability identifies the opportunity; the decision engine establishes the monetary economics and risk. Under the simplified two-outcome illustration, if right net gain = $5 and if wrong net loss = $10 (both inclusive of costs), expected net per opportunity = 0.90 × $5 − 0.10 × $10 = $3.50. Nine wins and one loss would net $35 over ten opportunities; this is illustrative, not a promise of nine wins or a recommendation to place a trade. The break-even net gain for a $10 net loss at 90% is $10/9, approximately $1.11; strictly positive expectation requires more. The 90% must apply to the modeled outcomes, not merely direction if timing, costs or fills can change payoff.

### Existing risk rules checked against main 369b4586ba23cf993f9b78bea03f71004dc631e0
- Initial paper bank: $500. Per-trade commitment including fees up to 20% of actual current equity ($100 at $500). Total commitments must fit available equity.
- Existing Warren code caps daily loss at the lesser of $10 and 5% of equity ($10 at $500); it reserves existing committed exposure plus proposed cost and fees against projected daily loss. It stops new entries at the loss limit. $10 daily net profit target does not force a trade or impose a profit ceiling.
- $100 is a sizing ceiling, not permission to risk $100. With no realized P&L or existing exposure, current Warren code would reject a $100 long-option commitment because the full premium and fees are at risk and exceed the $10 daily loss budget. A hypothetical $5 gain/$10 loss can be considered only if executable within all verified restrictions, including full potential loss; a stop-loss is not a guaranteed cap.
- The previously discussed 30% ($150) aggregate capital limit could not be verified in the current investment rules or Warren implementation. Do not adopt it as a new rule or represent it as enforced without reconciliation. The verified combined commitments constraint is available equity plus the projected daily-loss gate.
- Existing rules: [Investment rules](INVESTMENT_RULES.md), [Behavior rules](MIDAS_BEHAVIOR_RULES.md), [Warren risk implementation](../agents/agent_03_warren/risk.py). Preserve the stricter applicable approved restrictions; reconcile discrepancies before implementation.

## Status
Design record only. No dates, new work packages, code changes, spending, trading authority, or release decision. Implementation status and readiness are not established by this document.
