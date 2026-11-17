# Midas logic hardening — 2026-11-17

This change closes the issues found in the full-code review. It does not authorize live trading.

## Correctness

- Replay horizons count completed one-minute bars in the same regular trading session. Overnight and weekend gaps cannot satisfy an intraday horizon.
- Multi-symbol predictions require candle data keyed by symbol; replay never silently chooses an alphabetical first symbol.
- Jones validates finite, timezone-aware, contiguous one-minute OHLCV data and reports insufficient completed 3/5-minute bars without crashing.
- Jones VWAP resets to the latest trading session. Bollinger deviation is explicitly population standard deviation.
- Carnac suppresses simple negated/refuted directional phrases and labels confidence as an uncalibrated heuristic evidence score.
- Carnac evaluation preserves input time, prediction time, and signal age separately.

## Evaluation

- Combination dollars are labelled overlapping, non-additive associations.
- Conditional lift compares observations containing a combination against observations without it. It is not labelled causal contribution.
- Ben independently calculates candidate rule holdout improvement and drawdown. A caller-provided `passed` label is not accepted.
- No-trade decisions may be scored when an actual counterfactual true-net outcome is later available.
- Profit-target status is provisional while any cost is pending or the monthly baseline is still an estimate.
- Closed option outcomes require actual option bid/ask data and use entry ask / exit bid, fees, and slippage. Stock direction is never converted into an estimated option profit.

## Safety and operations

- Every paper order has a canonical fingerprint. Warren and Felix approvals must match that exact order before Barry can submit it.
- Joe actionable decisions require both Carnac and Jones evidence.
- Warren includes proposed fees and a daily-loss gate in addition to exposure and available-equity checks.
- The paper orchestrator stores idempotent events in SQLite, retries bounded failures, and preserves restart state.
- Evaluation lineage rejects self-reference, cycles, lookahead, and paper/live mixing.
- Retention planning protects every ancestor of active evidence. Cleanup remains explicit and auditable.

## Deliberately unresolved external requirements

- Starting account equity has no repository default. Each run must receive the actual paper-account equity. This avoids silently choosing between previously discussed $500 and $1,000 examples.
- Webull credentials and actual option quote history are still required before a broker-connected paper run.
- The $10 daily target remains a measurement target, not a promise or a reason to override risk controls.

The complete regression suite is enforced by `.github/workflows/logic-hardening.yml`.
