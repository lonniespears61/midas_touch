# 05 Trader Joe — Trade and position manager

Status: agreed design / folder scaffold, not a deployed agent.

## Responsibilities
Combine Carnac forecasts with independent Jones data. Decide enter, hold, exit, reverse or do nothing. Aim to enter ahead of predicted moves without mandatory price confirmation. Request Jones updates; take available net profit even when movement falls short or Carnac never predicted it. Manage positions through confirmed close.

## Boundaries
Seek required Warren approval and Felix validation before Barry execution. Never duplicate unresolved orders. Purchased options are sold to close before the configured expiry cutoff; no exercise. Profit/loss thresholds and cutoff buffer remain open.

## Name origin
Specific naming inspiration was not recovered; preserve the chosen name without inventing a reference.
