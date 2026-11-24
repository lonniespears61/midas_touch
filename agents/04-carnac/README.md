# 04 Carnac — Predictive analyst

Status: first transparent review implementation; paper-evaluation only.

## Responsibilities
Carnac forecasts SPY's next move from the price at forecast time. Start with how SPY has been moving and consider relevant news already known at that moment. Carnac can form or revise an outlook while the news feed is quiet. Record the market observation and forecast times so Ben can distinguish movement already seen from movement still ahead. Each evaluation produces **up**, **down**, **no prediction**, or **hold steady**.

The forecast record includes the affected symbol, timestamps, horizon, estimated magnitude, confidence, rules fired and invalidation conditions so Ben can review each call. Ben counts every result. A hold-steady call needs a price-change tolerance recorded before evaluation to be graded. The default rules leave this tolerance open. Jones supplies market observations independently. Joe decides whether a trade is worthwhile.

## Current implementation
- `carnac.py` currently reads only Cronkite's JSONL outbox. Supplying timestamped Jones observations to the forecast is an open implementation task.
- `rules.json`: versioned, user-reviewable directional rules.
- `test_carnac.py`: tests predictions, refusals, conflicts and the no-trade boundary.
- Confidence is capped at 80 during this review stage.
- No price movement is used as the sole basis for a prediction.

## Boundaries
Send hypotheses toward Trader Joe only after this development gate is approved. No direct Mr. Jones link or reverse flow to Cronkite. Does not choose or execute trades. No broker connectivity.

## Name origin
Carnac the Magnificent, Johnny Carson's psychic character; confirmed in earlier discussion.

## BOAZ review boundary

Jones owns market measurements. Carnac interprets movement alongside news. The routing of timestamped market context into Carnac remains open. Ben evaluates candidate indicators on unseen data before their use as active forecasting rules.
