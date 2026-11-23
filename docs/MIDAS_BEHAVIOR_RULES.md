# Midas behavior rules

These rules govern how Midas handles information, authority, orders and records. They apply to every paper strategy. The [investment rules](INVESTMENT_RULES.md) cover trade selection, sizing and exits.

| Area | Rule | Current state |
|---|---|---|
| Authority | Use Webull PaperTrade only. Keep credentials and signed requests private. | The paper order adapter uses the sandbox. |
| Data freshness | Verify the exact option contract before placing a paper order. Require a two-sided bid and ask, an explicit zero delay and a current quote timestamp. | Barry checks immediately before claiming the order. The initial maximum quote age is five seconds. Status checks and cancellations remain available. A fresh quote alone says nothing about how old the underlying news or decision is. |
| News and price evidence | Cronkite records when Midas first sees a story, preserves its credibility and sends it to Carnac. Jones independently supplies prices to Joe. Use only evidence available at the decision time. | Cronkite enforces at least three minutes between polls of each source. This limits how quickly a headline can reach Joe. [Coverage policy](../agents/01-cronkite/COVERAGE_POLICY.md) |
| Order authority | Joe proposes the order, Warren assesses risk, Felix validates the exact contract and quantity, and Barry submits the approved order. Preserve an unresolved order's identity across retries. | The Webull adapter checks bound approvals and keeps a durable submission journal. [Execution details](../agents/06-barry/README.md) |
| Position monitoring | Joe must review open positions at least every five minutes. Confirm a close from fills and the remaining position. Escalate an unfilled or failed close to Lonnie through News Boy. | The scheduled monitor reads the account every five minutes. Autonomous exit management and alert delivery are still open. |
| Accounting and evaluation | Ben records the rule version, scores forecasts separately from trades, and includes fees, subscriptions and attributable Codex usage in true net. A missing bill keeps the result provisional. | Ben supports these costs. Paper experiments require separate evaluation data. [Financial baseline](FINANCIAL_PERFORMANCE_BASELINE.md) · [Evaluation record](EVALUATION_RECORD.md) |
