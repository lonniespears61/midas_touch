# 05 Trader Joe — Trade and position manager

Status: deterministic paper-only decision-record skeleton; no broker access.

## Current implementation

`joe.py` records versioned enter, hold, exit, reverse or do-nothing decisions. The standard actionable decision requires both Carnac and Jones input IDs. An independent exit can instead use a matching paper-position review with available quantity. It does not yet select an action autonomously; strategy rules remain to be built and evaluated by Ben.

## Responsibilities

Combine Carnac forecasts with independent Jones data. Decide enter, hold, exit, reverse or do nothing. Aim to enter ahead of predicted moves without mandatory price confirmation. Request Jones updates; take available net profit even when movement falls short or Carnac never predicted it. Manage positions through confirmed close.

## Boundaries

Seek required Warren approval and Felix validation before Barry execution. Never duplicate unresolved orders. Purchased options are sold to close before the configured expiry cutoff; no exercise. Profit/loss thresholds and cutoff buffer remain open.

## Name origin
Trader Joe's wordplay. Confirmed by Lonnie on December 7, 2026.
