# 13 Ops — Operations manager

Status: agreed design / folder scaffold, not a deployed agent.

## Responsibilities
Monitor system health with 15-minute operational checks. Communication failure design uses two-second timeout and two consecutive misses, immediate reporting, and pausing new trades. Report pauses/resumptions.

## Boundaries
Exact interaction between periodic checks and communication monitoring remains open. Pausing new entries must not be assumed to resolve existing positions; exit-failure handling requires specification.

## Name origin
Descriptive abbreviation of operations; no personal naming origin was recovered.
