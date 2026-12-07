# Midas behavior rules

These rules govern how Midas handles information, authority, orders and records. They apply to every paper strategy. The [investment rules](INVESTMENT_RULES.md) cover trade selection, sizing and exits.

| Area | Rule | Current state |
|---|---|---|
| Broker and data providers | Webull is the sole execution broker, regardless of the market-data provider. Route order placement, status checks and cancellations through Webull. Only Webull PaperTrade is authorized. Keep credentials and signed requests private. | Barry uses the Webull sandbox for orders and reconciliation. The current quote check also reads Webull. |
| Data freshness | Verify the exact option contract before placing a paper order. Require a two-sided bid and ask, an explicit zero delay and a current quote timestamp. | Barry checks immediately before claiming the order. The initial maximum quote age is five seconds. Status checks and cancellations remain available. A fresh quote alone says nothing about how old the underlying news or decision is. |
| News and price evidence | Cronkite records when Midas first sees a story, preserves its credibility and sends it to Carnac. Jones independently supplies prices to Joe. Use only evidence available at the decision time. | Cronkite enforces at least three minutes between polls of each source. This limits how quickly a headline can reach Joe. [Coverage policy](../agents/01-cronkite/COVERAGE_POLICY.md) |
| Order authority | Joe proposes the order, Warren assesses risk, Felix validates the exact contract and quantity, and Barry submits the approved order. Preserve an unresolved order's identity across retries. | The Webull adapter checks bound approvals and keeps a durable submission journal. [Execution details](../agents/06-barry/README.md) |
| Position monitoring | Joe must review open positions at least every five minutes. Confirm a close from fills and the remaining position. Escalate an unfilled or failed close to Lonnie through News Boy. | The scheduled monitor reads the account every five minutes. Autonomous exit management and alert delivery are still open. |
| Accounting and evaluation | Ben records the rule version, scores forecasts separately from trades, and includes fees, subscriptions and attributable Codex usage in true net. A missing bill keeps the result provisional. | Ben supports these costs. Paper experiments require separate evaluation data. [Financial baseline](FINANCIAL_PERFORMANCE_BASELINE.md) · [Evaluation record](EVALUATION_RECORD.md) |

## Four-stage market data and learning cycle

Owner approved December 7, 2026. Shared market data serves four distinct purposes:

1. Observation: determine current movement and indicated action.
2. Prediction: compare current conditions with historical patterns and record expected direction, magnitude and timing before outcomes are known.
3. Verification: compare forecasts with subsequent observations, including no-trade days; grade forecast accuracy independently of execution and net profitability.
4. Learning: identify lessons from successes, failures, missed opportunities and abstentions; test explanations and proposed improvements rather than treating correlation as proof.

Ben owns the learning process: develop and independently validate proposed rule adjustments, maintain versioned evidence, evaluation results and subsequent performance. Mr. Jones applies validated technical-analysis changes; Carnac applies validated prediction changes; Joe applies validated decision changes. Warren checks approved risk limits and Felix checks compliance. Preserve existing information-routing and execution authority. Ben cannot independently change risk limits, bypass existing activation approvals or activate unvalidated strategies. Freeze evaluation criteria and independent test periods before examining outcomes. Keep forecast grades, simulated results and actual paper fills distinct. Preserve existing data retention, cost and paper-only restrictions.

Implementation status: approved requirement; full feedback-loop integration and validation remain outstanding.
