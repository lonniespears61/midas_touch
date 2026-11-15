# 03 Warren — Risk manager

Status: agreed design / folder scaffold, not a deployed agent.

## Responsibilities
Assess exposure, sizing and loss limits independently. Return risk decisions with reasons. Earlier repository design records a $500 paper account and 20% maximum single-trade cost including fees; implementation must reconcile these with current equity and aggregate risk policy.

## Boundaries
Administrative contract/quantity/duplicate checks belong to Felix. Closing-order approval routing remains an explicit open decision; do not silently remove the existing approval requirement.

## Name origin
Warren Buffett; association recorded in earlier design discussion.
