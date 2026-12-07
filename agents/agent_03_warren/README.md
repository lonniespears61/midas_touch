# 03 Warren — Risk manager

Status: deterministic paper-only risk skeleton using the recorded baseline; unresolved policies remain open.

## Current implementation

`risk.py` enforces positive account values, the recorded 20% maximum proposed cost per trade and total commitments within equity. It emits a versioned risk-decision record linked to Joe. Current equity defaults are never invented.

## Boundaries

Administrative checks belong to Felix. Closing-order approval routing, aggregate loss/exposure rules and exit policy remain open and must fail closed until decided.

## Name origin
Warren Buffett. Confirmed by Lonnie on December 7, 2026.
