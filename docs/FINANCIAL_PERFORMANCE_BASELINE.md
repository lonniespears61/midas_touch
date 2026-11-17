# Midas financial-performance baseline

Decision date: November 17, 2026. These are reporting requirements, not evidence of profitability and not authorization for live trading.

## Initial objective

- Initial target: $10 true net profit per trading day.
- The target may grow later, but no automatic growth rule has been approved.
- The target must never force a trade. A no-trade day is reported as such.

## Approved fixed operating cost

Current go-live planning amount: $20.59 per calendar month.

- Cloud server: $12.00
- Daily server backup: $3.60
- Webull Nasdaq Basic Non-Display OpenAPI: $0.00
- Webull OPRA Real-Time Non-Display OpenAPI: $4.99

This amount is a planning baseline until actual invoices replace it. Transaction fees and taxes are recorded separately at their actual amounts.

The monthly fixed cost is allocated across the actual number of exchange trading days in that month for daily reporting. Monthly reconciliation must deduct exactly $20.59 once, including months or days with no trades. It must not be deducted once per trade.

## Required calculations

Trading profit is reported before fixed operating costs but after trade-level broker and regulatory fees:

```
trading_profit = realized_gains - realized_losses - trade_level_fees
```

True net profit includes the allocated operating expense:

```
daily_operating_allocation = 20.59 / actual_trading_days_in_month
daily_true_net = daily_trading_profit - daily_operating_allocation
monthly_true_net = monthly_trading_profit - 20.59
```

For a 21-trading-day illustration only:

- Target true net: $210.00
- Required trading profit before fixed operating cost: $230.59 plus any fees not already included
- Average required trading profit: about $10.98 per trading day plus any fees not already included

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
