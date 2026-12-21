# MIDAS — New direction
Design discussion record | December 18, 2026 | No implementation authorization or timeline

## Objective and approach
Consistent cumulative net profit after all costs. Treat this as a new plan, not an extension of the former architecture. Determine requirements first; reuse existing code, data and services only where they meet those requirements. Preserve all approved safety, spending and activation restrictions. Paper first; no live orders or operational restart authorized by this document.

## 1. Trading machine — first priority
Provide the online tools, broker connectivity, market data and order lifecycle needed to trade stocks and options expiring today (0DTE) or the next trading day (1DTE), and monitor held positions. Execute authorized buy/sell/hold instructions independently of the source of the decision. Verify positions, order status, fills, available funds, data freshness, risk and costs. Webull PaperTrade remains the only authorized execution environment; instrument expansion is a design goal, not permission to trade beyond current approved scope.
Keep essential failure detection, safe handling of missing/invalid data and existing required notifications; reuse existing monitoring where practical. Limit new monitoring development on the first pass. Comprehensive operational monitoring and recovery are later live-readiness work, not grounds for weakening existing safeguards.

### Mandatory paper/live mode switch — owner requirement
Use one trading engine and the same order, risk, position and accounting interfaces for paper and live trading. Changing from paper to live must be a controlled configuration change, not a source-code rewrite, new strategy implementation or separate trading engine. Default to PAPER; missing, invalid or inconsistent mode/account settings must prevent order submission. Separate broker environments, credentials, verified account identities, order journals and balances; never fall back from paper to live. Live mode remains disabled until readiness checks and explicit owner authorization are satisfied. Mode changes require no unresolved orders or open exposure requiring management; reconcile and verify the target account before enabling execution. Include the active mode in human-readable output. Test paper/live routing, accidental cross-account prevention and the switch without submitting real orders. Candidate engine selection must verify this capability; a simulator is not broker-confirmed paper trading. No live activation is authorized by this requirement.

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
- **Mandatory existing rule, reaffirmed by Lonnie December 18:** total simultaneous investment commitments must not exceed 30% of current account equity ($150 at $500). The omission from the inspected rules and Warren implementation is a defect, not a policy change. Correct it in the first trading-machine iteration and require verified enforcement before accepting that iteration. Include held positions and outstanding entry commitments, including fees, without double-counting partial fills. Apply the 20% individual cap and 30% combined cap independently of available funds and the stricter daily-loss constraint. Closing orders that reduce exposure must remain available under existing covered-close controls.
- Acceptance checks: at $500 equity, the aggregate cap is $150 and individual cap is $100; $90 existing commitment plus $60 proposed meets the aggregate cap, while $90 plus $60.01 exceeds it (all other restrictions still apply). Test fee inclusion, changing equity, pending orders, partial fills, simultaneous entries, and release of commitments only after confirmed cancellation or closure. Isolate cap tests from stricter daily-loss checks and verify integrated enforcement of both. Update the investment rules and risk implementation when implementation is authorized; no code change yet.
- Existing rules: [Investment rules](INVESTMENT_RULES.md), [Behavior rules](MIDAS_BEHAVIOR_RULES.md), [Warren risk implementation](../agents/agent_03_warren/risk.py). Preserve the stricter applicable approved restrictions; reconcile discrepancies before implementation.

## 6. Trading bank growth and monthly profit withdrawals
Owner approved December 18, 2026.
- Retain realized net profits in the trading bank until withdrawn; realized losses reduce it. Recalculate the 20% individual and 30% aggregate investment limits before each new entry using current account equity. Separately require sufficient broker-confirmed available funds/buying power; unrealized gains are not spendable cash. Existing daily-loss restrictions remain unchanged.
- At month end, calculate realized net trading profit after all costs. Withdraw an owner-configurable percentage of positive monthly net profit; retain the balance for compounding. No profit withdrawal for a zero or negative net-profit month. Owner specifies an initial 50% withdrawal rate for paper trading only; retain the other 50% of positive monthly net profit. The rate remains configurable. Do not initiate any real transfer.
- Example only: $500 starting bank + $200 monthly net profit − $100 withdrawal at the approved paper-trading 50% rate = $600 remaining bank, $120 individual cap and $180 aggregate cap.
- Paper mode simulates withdrawals in the financial ledger without moving funds. Use unique monthly records to prevent duplicate withdrawals, and reconcile simulated available capital and investment limits to the reduced paper bank. For future live use, any actual transfer must be separately authorized and supported by available settled cash; no transfer may compromise existing obligations or risk limits.
- Verify compounding after a gain and loss, a profitable month with a simulated withdrawal, a nonprofitable month with no withdrawal, and recalculated limits after withdrawal. Verify the initial configured paper rate is 50%; any live withdrawal percentage requires a separate owner decision.

## 7. Temporary human-readable outputs
Every development phase must provide simple plain-text actual results sufficient for the owner to verify functionality. No GUI, dashboard or polished interface required. Example: a paper stock order output identifies ticker, buy/sell, confirmed filled quantity, actual fill price, total and Webull confirmation; a rejected order states the reason. A broker acknowledgment alone is not a confirmed fill. Use the same lightweight convention for predictions, decisions, news adjustments, learning and net results. Label synthetic or illustrative output clearly. Include monthly net profit, withdrawal amount and remaining trading bank in the accounting output. The interface is a temporary demonstration tool.

## 8. Phase 1 — discrete capability register
Each item requires a minimal implementation or verified reuse, an acceptance example and plain-text evidence. The sequence does not imply that every item requires new code. Do not claim a capability on the basis of an unverified assumption.

| ID | Capability |
|---|---|
| 1.01 | Connect to Webull PaperTrade |
| 1.02 | Retrieve current equity and buying power |
| 1.03 | Retrieve holdings |
| 1.04 | Retrieve outstanding orders |
| 1.05 | Verify controlled paper/live configuration switch and account separation |
| 1.06 | Retrieve real-time stock prices |
| 1.07 | Identify 0DTE contracts |
| 1.08 | Identify 1DTE contracts |
| 1.09 | Retrieve real-time option prices |
| 1.10 | Verify quote freshness and availability |
| 1.11 | Accept standardized trading instructions |
| 1.12 | Enforce 20% individual investment cap |
| 1.13 | Enforce 30% combined investment cap |
| 1.14 | Enforce available buying power |
| 1.15 | Enforce existing daily loss restrictions |
| 1.16 | Recalculate caps as the bank changes |
| 1.17 | Buy stock |
| 1.18 | Sell held stock |
| 1.19 | Buy 0DTE option |
| 1.20 | Sell to close 0DTE option |
| 1.21 | Buy 1DTE option |
| 1.22 | Sell to close 1DTE option |
| 1.23 | Confirm actual fills through Webull |
| 1.24 | Cancel outstanding orders |
| 1.25 | Handle partial fills |
| 1.26 | Prevent duplicate orders |
| 1.27 | Monitor holdings |
| 1.28 | Calculate current position value |
| 1.29 | Calculate unrealized P&L |
| 1.30 | Monitor option expiration deadlines |
| 1.31 | Execute authorized closing instructions |
| 1.32 | Confirm closed positions |
| 1.33 | Record completed transactions |
| 1.34 | Account for all costs |
| 1.35 | Calculate realized net P&L |
| 1.36 | Update trading bank |
| 1.37 | Calculate daily net P&L |
| 1.38 | Calculate monthly net P&L |
| 1.39 | Simulate withdrawal of 50% of positive monthly net profit |
| 1.40 | Retain remaining profits for compounding |
| 1.41 | Reconcile financial records with Webull |
| 1.42 | Detect connection failures |
| 1.43 | Prevent unsafe transactions during failures |
| 1.44 | Reuse existing critical failure notifications |

Phase acceptance additionally requires actual authorized paper buy-to-close demonstrations for all three instrument categories, correct accounting and simple human-readable output. No GUI. Actual broker fills require market availability, supported broker capabilities and existing supervised release authorization; offline demonstrations are not substitutes.

## 9. Initial performance targets
Provisional engineering targets, subject to measurement and existing safety requirements:
- Streaming market receipt continuous; process/store received market data under 100 ms.
- Known pattern recognition, baseline probability, knowledge adjustment, decision and risk assessment each under 100 ms.
- Process newly received news under 5 seconds; evaluate completed predictions under 5 seconds. Measure upstream delivery latency separately.
- Instruction to order submission under 1 second including risk checks; measure instruction-to-confirmed-fill separately, since broker fill times are not controllable. Buy and sell both. Keep connections and verified data ready; no bypass of checks.
- Update holdings and record confirmed transactions under 1 second. Target relevant market data receipt to submission under 1.5 seconds; measure end-to-end rather than merely adding component budgets. Background discovery and learning must not block the execution path.
- Record actual elapsed times with the plain-text outputs. No language-model calls in the time-critical execution path.

## 10. Development and communication rules
Human communication: conversational English, normally under 100 words, answer first, product capability and RED/GREEN status only where useful; avoid unnecessary repetition. Machine-to-machine instructions: complete and precise, with requirement IDs, scope, existing source, dependencies, expected outputs, acceptance cases, constraints and handoff evidence. No arbitrary word cap for technical instructions.
Use the following workflow: define requirement and expected behavior; inspect actual existing source and target environment; choose smallest necessary change; implement; verify targeted and applicable regression tests; integrate and independently accept; record evidence and close. One discrete deliverable at a time, parallelize only independent scopes. No assumptions about broker/API functionality, dependency availability, current files or owner business intent. Separate proposals from approved requirements; resolve material ambiguities before implementation. No unnecessary refactoring or dependencies.
For repeated errors, inspect the actual error and known prior resolutions, identify root cause and verify the fix. After two unsuccessful correction attempts, reassess rather than repeat the same approach. Keep a lightweight shared record of error, root cause, fix and evidence. Group tests to avoid unnecessary cycles, never skip necessary safety verification. ChatGPT owns requirements, coordination and independent acceptance; Work handles suitable offline implementation and testing when available; Codex handles local Windows integration and broker verification. Lonnie owns business decisions and final product acceptance. Do not assume Work has local PC access. Preserve current worker ownership and GitHub rules.

## Mandatory reuse-before-development rule — owner approved
Before authorizing or writing new code for any capability, investigate existing solutions in this order: (1) complete working systems, including BOAZ when accessible and permitted; (2) established open-source projects; (3) supported SDKs and libraries; (4) existing MIDAS code; (5) custom development only as a last resort. Consider complete reusable components before extracting individual pieces. The search order is not an obligation to adopt a larger system when a smaller supported component is a better fit. Evaluate compatibility, demonstrated functionality, safety, maintenance, licensing/permission, integration effort, and total cost. No new spending or weakening of approved restrictions.
For each assignment, record the requirement, candidates examined, reuse/configure/adapt/build decision and concise supporting evidence. If an existing solution meets the requirement, reuse it; if adaptation is needed, make the smallest justified change. Custom development requires documented evidence that available options cannot adequately satisfy the requirement, and PM acceptance before assignment. Do not repeat a completed search unless requirements or evidence change. Apply this rule to every phase and all AI workers (Chat, Work, Codex and any future worker), including broker connectivity, order handling, mathematics, storage and monitoring. Concentrate original development on requirements that existing solutions cannot meet. The burden of justification is on rebuilding, not reusing. This rule does not authorize implementation or restart during the owner-directed suspension.

### Mandatory copyright and license compliance
Respect copyright, software licenses, contractual data-use restrictions and intellectual property rights in every reuse decision. Before copying, adapting, integrating or redistributing third-party code, libraries, documentation, datasets or other assets, verify and record the source, applicable license or explicit permission, permitted uses and relevant obligations (including attribution, notices, modification disclosures and source-distribution requirements where applicable). Verify compatibility with MIDAS's intended use and distribution, including dependencies. Public availability, private repository access or AI-generated reproduction does not itself establish permission. If rights are absent, unclear or incompatible, do not copy or incorporate the material; obtain permission or choose a compliant alternative or independently implement permitted functionality without copying protected expression. Preserve required notices and license records. Apply this requirement to every worker and phase, including BOAZ, market data and AI-assisted code. No copyright or license exception may be assumed to save development time.

**BOAZ permission:** On December 20, 2026, Lonnie confirmed that Quinn has granted permission for any use of BOAZ. Treat Quinn-owned BOAZ material as authorized for reuse, adaptation and integration, subject to any separate third-party code, dependency, data or service terms. Preserve applicable attribution and notices. The permission is owner-reported; no independent license verification or operational validation is implied.

## 11. Saturday, December 19 — proposed work sequence
This is a next-session plan, not a deadline or activation order. US stock/options regular sessions are closed Saturday; do not attempt to demonstrate actual market fills during the weekend.
1. Chat/PM: reconcile Phase 1 register with main, open PRs, current issue #11 ownership and evidence. Mark each item verified reusable, needs adaptation, missing or not yet verified. Prepare scoped acceptance examples, especially paper account, quote evidence and 20%/30%/daily loss rules. Do not assume existing components work operationally.
2. Work, when available: inspect and prepare offline implementation for missing or defective independent capabilities. Start with the aggregate cap and its fee/pending/partial-fill cases if ownership and integration dependencies permit. Verify reuse before coding. Do not create conflicting branches or duplicate existing assignments. Produce actual plain-text outputs and independent evidence; no broker order or runtime changes.
3. Codex, when allowance returns and authorized: verify local repository and environment, preserve uncommitted work, reconcile relevant branches, and verify read-only paper account connectivity and separation. Then integrate accepted components and execute targeted and applicable regression tests on Windows, including offline execution lifecycle, latency measurement and bank accounting. No real orders, live funds, deployment or automatic restart. Account/market data checks remain subject to existing permissions; unavailable fresh session evidence remains RED.
4. Chat/PM: independently review evidence, resolve discrepancies and prepare the next authorized market-session demonstration. Do not declare actual broker execution GREEN without confirmed fills. The owner suspension, supervised paper-order release requirements and current spending rules remain in force.
First deliverable: a verified capability/reuse register and the first independently demonstrable Phase 1 capability, not another speculative architecture. No new automation or scheduled operational restart is authorized by this plan.

## Status
Design and next-session planning record. No code changes, spending, trading authority, release decision or new worker assignment is made by this document. Implementation status and readiness require evidence.

## 12. LumiBot Phase 1 gap review — December 20, 2026
Documentation-based review, not runtime acceptance. Candidate: intact local LumiBot library, Webull adapter. Sources: https://lumibot.lumiwealth.com/brokers.webull.html ; https://lumibot.lumiwealth.com/environment_variables.html ; https://github.com/Lumiwealth/lumibot/blob/dev/llms.txt ; https://lumibot.lumiwealth.com/lifecycle_methods.on_filled_order.html ; https://github.com/Lumiwealth/lumibot . GPL-3.0 obligations apply including any distribution to Quinn. Verify exact package version, dependency licenses and local Windows/Python 3.14 installation before adoption. No hosted subscription or spending approved.

Missing MIDAS-specific integration (18 IDs):
- 1.11 standard instruction interface: thin adapter, reuse MIDAS schema.
- 1.12–1.16: reuse Warren for 20% per trade, 30% aggregate (correct missing enforcement), buying power, daily loss, dynamic caps. Include costs, pending orders and partial fills.
- 1.26: reuse durable order journal/idempotency and reconcile uncertain broker acknowledgments.
- 1.33–1.41: reuse Felix/BOAZ where suitable for durable fills, all costs, realized P&L, trading bank, daily/monthly results, 50% positive monthly simulated withdrawal, retained profit and broker reconciliation.
- 1.43–1.44: reuse MIDAS fail-closed safeguards and critical Telegram escalation.

Documented or generic capabilities requiring specific Webull/MIDAS verification (13 IDs):
- 1.05: configuration-only mode switch and account isolation, no live placement.
- 1.06–1.10: real-time stock/option quotes, exact same/next trading-day expirations, entitlement and freshness.
- 1.19–1.22: broker-confirmed entry/exit for exact 0DTE and 1DTE contracts.
- 1.25: partial-fill handling (developer explicitly identifies qualification gap).
- 1.30: expiry monitoring and assignment/expiry behavior (developer qualification gap).
- 1.42: detect connection failure and reconcile after reconnect.

Remaining 13 IDs have documented framework capability, not local acceptance: 1.01–1.04 account/balance/positions/orders; 1.17–1.18 stock entries/exits; 1.23–1.24 broker fill/cancel; 1.27–1.29 holdings/value/unrealized P&L; 1.31–1.32 close and confirm flat. Confirm all against Webull and local environment. Measure existing latency requirements separately. Paper/live safety, operational recovery, account permission and quote freshness are not inferred from documentation. No requirement is declared operationally GREEN.

Decision: proceed to local feasibility verification only upon owner authorization, before writing any missing functionality. Verify library functions and reuse existing MIDAS components; do not treat integration gaps as instructions to rewrite. No trading, implementation, installation or restart authorized by this review.
