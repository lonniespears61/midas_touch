# Probability baseline — first deliverables
December 20, 2026. Independent research workstream; no trading or runtime activation.

## Existing evidence reused
Source: [WP2B](WP2B_MARKET_BEHAVIOR.md), main 369b4586ba23cf993f9b78bea03f71004dc631e0. For a nonflat five-minute block, the next disjoint block had the following relative direction frequencies. These are previously calculated historical aggregates, not a new row-level run.

| Split | Eligible pairs | Same direction | Opposite direction | Unchanged |
|---|---:|---:|---:|---:|
| 63 development sessions | 4810 | 48.09% | 51.04% | 0.87% |
| 27 previously inspected evaluation sessions | 2054 | 46.25% | 52.63% | 1.12% |

The 63-session unconditional five-minute close-to-close absolute movement averaged 5.32 bp, and the 15-minute equivalent 9.07 bp. These are different observation populations from the directional-block pairs and must not be attached to their outcomes as conditional magnitudes. Neither finding establishes an actionable directional edge or an option return.

## New calculator
Reuse NumPy and the existing WP2B forward-return kernel, horizons and SHA-256 of the verified WP2A CSV. The fixed example feature counts upward, downward and unchanged close-to-close changes over eight elapsed completed one-minute moves (nine prices), without asserting that this feature predicts returns. It deliberately ignores their sequence in this first pass. For each horizon (1, 3, 5, 15, 30, 60 minutes) compute the empirical frequencies, counts, conditional mean absolute magnitudes in basis points for each direction and pooled signed/absolute means. Output sample/session counts, source digest and development dates. Do not invent results for absent groups. No smoothing or optimized parameters; no indicator weights. Use only the first 63 previously inspected sessions; prevent gaps, incomplete sessions and cross-session labels. This is a static offline research table, not a timestamped live forecast or strategy. A real forecast must use historical observations available before its issue time. Overlapping observations are not independent; fresh prospective calibration and uncertainty checks remain necessary.

## Verification and limitation
Four targeted synthetic tests passed in an isolated Linux Python/NumPy harness using the exact existing WP2B forward function, constants and new files. Tested pattern alignment (5 up, 3 down), three-outcome probabilities, conditional magnitude, absent observations, session isolation and invalid prices. This was not a full repository regression or Windows test. Source-file hashes are checked on GitHub. The verified original SPY_all.csv is absent from this environment; Drive has a 2.18 GB compressed market-wide DBN archive, not the processed CSV. No reserved WP2H outcomes accessed, no new data purchases. New conditional empirical probabilities and magnitudes cannot be reported until the original CSV is available. Status: calculator implemented and synthetically tested; empirical run incomplete. No GREEN for a working probability engine.

Run from repository root with existing research environment:
    
    C:\PremarketResearch\.venv\Scripts\python.exe -B -m unittest research.test_probability_baseline
    C:\PremarketResearch\.venv\Scripts\python.exe -B research/probability_baseline.py C:\PremarketResearch\data\processed\WP2A_SPY_20261124\SPY_all.csv

Keep new code separate from Codex mechanical engine; no changes to any agent, trading, risk, accounting, monitoring or scheduler.
