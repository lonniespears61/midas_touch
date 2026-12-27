# Midas financial-performance baseline

Decision date: November 17, 2026. These are reporting requirements, not evidence of profitability and not authorization for live trading.

## Initial objective

- Initial target: $10 true net profit per trading day.
- The target may grow later, but no automatic growth rule has been approved.
- The target must never force a trade. A no-trade day is reported as such.

## Monthly operating cost

The November 17 infrastructure and data estimate was $20.59 per calendar month.

- Cloud server: $12.00
- Daily server backup: $3.60
- Webull Nasdaq Basic Non-Display OpenAPI: $0.00
- Webull OPRA Real-Time Non-Display OpenAPI: $4.99

Effective November 19, operating cost includes the actual subscriptions and Codex usage attributable to building, testing, maintaining and running Midas, including the paper phase. Count the whole charge for a dedicated subscription. For a shared plan, document how the Midas share was determined and enter that amount. Count any separately billed Codex usage once. If all usage is covered by a subscription, record the plan share under subscriptions and a verified zero for additional usage.

Reconcile each calendar month's charges against billing statements. Allocate the monthly total over the actual exchange trading days, including days with no trades. Record other incremental costs once in the period incurred. Until all expected charges and shared allocations are known, mark true net and target performance provisional. Keep invoice and account details private.

## Required calculations

Trading profit is reported before fixed operating costs but after trade-level broker and regulatory fees:

```
trading_profit = realized_gains - realized_losses - trade_level_fees
```

True net profit includes the allocated operating expense:

```
monthly_billed_cost = subscription_shares + separately_billed_codex_usage + other_monthly_costs
daily_operating_allocation = monthly_billed_cost / actual_trading_days_in_month
daily_true_net = daily_trading_profit - daily_operating_allocation - daily_incremental_cost
monthly_true_net = monthly_trading_profit - monthly_billed_cost - monthly_incremental_cost
```

For a 21-trading-day month, the target is $210 after all costs. Trading profit after trade fees must cover $210 plus the month's billed and incremental costs.

The actual monthly target is $10 multiplied by the actual number of trading days, not a permanent assumption of 21 days.

## Ben measurements

Ben must report:

- closed trades;
- winning trades and losing trades;
- winning-trade percentage;
- average winning trade;
- average losing trade;
- payoff ratio;
- expectancy per closed trade;
- gross realized gain;
- gross realized loss;
- trade-level fees;
- trading profit before fixed operating cost;
- fixed operating cost allocated and reconciled;
- true net profit;
- progress against the $10 true-net-per-trading-day objective.

Expected value per closed trade:

```
expectancy = (win_rate * average_win) - (loss_rate * average_loss)
```

Win rate alone is not a success claim. A high win rate can still lose money when losses are larger than wins. No Midas success rate exists until completed paper trades supply evidence. Results must identify paper versus live mode and must never combine them.

## Change control

Ben may propose findings or rule changes but cannot install them automatically. Any later change to the fixed cost, profit objective, performance definition or strategy rule must be explicit and versioned.


## Jimmy daily account evidence (December 26)

Use `midas_core.paper_fill_report.jimmy_account_review` to adapt the existing `closed_session` calculation to Jimmy's `account_review` interface for fully reconciled, flat same-day SPY option sessions, including verified no-trade days. The accounting caller must establish actual paper-account identity, complete current-session execution coverage (including every execution in a cumulative order), absence of exercise/assignment and open orders, verified opening/closing positions and actual per-order charges. Provide the existing operating-cost reconciliation; incomplete billing remains provisional.

The trusted settlement adds explicit source provenance, observation time, `execution_coverage_verified`, `same_session_execution_ids`, `exercise_or_assignment`, `open_orders` and a bank record with verified identity, session, currency, provenance, opening/closing observations and verified net nontrade balance movements. Bank uses the independently observed broker balance; it is not the opening balance plus daily true net. External operating expenses may affect true net without affecting broker equity. The bank bridge requires the exact independently reconciled balance difference after broker fees and net nontrade movements. Per-instrument return uses realized entry cost including entry fees; daily true-net return uses opening bank. No new ledger or provider call is introduced.

Missing/inconsistent evidence returns no complete review. This adapter is not evidence authentication, stock/carryover settlement, live-mode support or an immediate closing-position alert. Existing stock holding exceptions remain unchanged; verified positions and exceptions must be handled independently of complete financial settlement. Local Barry/Operations integration and actual same-account bank/fill/fee evidence remain required before reporting actual financial figures. Never create synthetic settlement data for operational use.
