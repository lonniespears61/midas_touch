# 04 Carnac — Predictive analyst

Status: first transparent review implementation; paper-evaluation only.

## Responsibilities
Receive only Cronkite candidates and produce an affected symbol, direction, magnitude, horizon, confidence, exact rules fired and invalidation conditions. Produce `no-clear-prediction` whenever directional evidence is absent, conflicting or lacks an identifiable symbol/systemic SPY pathway.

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
