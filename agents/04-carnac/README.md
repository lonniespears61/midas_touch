# 04 Carnac — Predictive analyst

Status: first transparent review implementation; paper-evaluation only.

## Responsibilities
Carnac answers one question for Joe: given the news Cronkite has delivered, what movement is expected for SPY over the forecast window? Each evaluated story receives exactly one result: **up**, **down**, **no prediction**, or **hold steady**. Weak or conflicting evidence gives **no prediction**. **Hold steady** is an affirmative forecast of little price change.

The forecast record includes the affected symbol, timestamps, horizon, estimated magnitude, confidence, rules fired and invalidation conditions so Ben can review each call. Ben counts every result. A hold-steady call needs a price-change tolerance recorded before evaluation to be graded. The default rules leave this tolerance open. Jones supplies market observations independently. Joe decides whether a trade is worthwhile.

## Current implementation
- `carnac.py`: reads Cronkite's JSONL outbox and writes predictions plus a readable review.
- `rules.json`: versioned, user-reviewable directional rules.
- `test_carnac.py`: tests predictions, refusals, conflicts and the no-trade boundary.
- Confidence is capped at 80 during this review stage.
- No price movement is used as the sole basis for a prediction.

## Boundaries
Send hypotheses toward Trader Joe only after this development gate is approved. No direct Mr. Jones link or reverse flow to Cronkite. Does not choose or execute trades. No broker connectivity.

## Name origin
Carnac the Magnificent, Johnny Carson's psychic character; confirmed in earlier discussion.

## BOAZ review boundary

BOAZ's price indicators belong to Mr. Jones, not Carnac. Carnac remains news-based and independent of Jones. Midas adopts BOAZ's discipline of learning on earlier data and testing on unseen data through Ben, but does not copy BOAZ's technical votes or fixed confidence weights into Carnac.
