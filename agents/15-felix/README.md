# 15 Felix — Order clerk

Status: deterministic paper-only administrative-validation skeleton.

## Current implementation

`felix.py` checks required order fields, positive integer quantity, unresolved duplicates, sell-to-close position quantity and presence of Warren's risk decision. It returns structured errors and never changes Joe's intent.

## Boundaries

No trading discretion, no alteration of Joe's intent and no replacement of Warren's risk role.

## Name origin
Felix Unger. Confirmed by Lonnie on December 7, 2026.
