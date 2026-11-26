# WP2D.3 · Meaningful market movement

**Management finding, November 26, 2026.** SPY's time of day helped estimate the size of its next five-minute movement. In the 27-session evaluation period, the clock-specific forecast reduced mean absolute error by **0.15 basis points** versus the pooled forecast (95% session-bootstrap interval for the reduction, 0.09–0.21 bp). The threshold-defined trend described sustained movement, but following it lost **3.38 percentage points** to WP2B's five-minute reversal benchmark on 1,984 matched calls. Retain the clock scale as an exploratory magnitude baseline. The evidence does not justify a directional trading rule.

## Protocol, information timing and shared implementation

The trial ledger was committed at `f709994` before outcome calculation. D3-M evaluates magnitude, D3-S classifies trend and tests direction, and D3-E evaluates exhaustion, continuation probability and remaining duration. One specification was scored for each trial. The first 20 sessions initialize the clock baseline. The remaining 43 development sessions end June 17; the 27 evaluation sessions span June 18–July 28. Every date had already been inspected in earlier research. [Frozen trial ledger](../research/WP2D3_TRIAL_LEDGER.md) · [WP2B baseline](WP2B_MARKET_BEHAVIOR.md) · [Independent review](WP2C_INDEPENDENT_REVIEW.md)

The research driver checks the WP2A digest and passes exact, completed regular-session one-minute bars to Pi. It builds a fixed grid of 78 five-minute slots per day. A missing minute makes its slot unavailable and interrupts trend history and forward labels. There were 35,100 regular-session minutes in this export. Sparse premarket and after-hours observations remain outside the grid. Availability is modeled at bar end; actual historical receipt times are unknown. The current session's returns never enter its clock scale. Updated scales during evaluation may use earlier completed evaluation sessions. Fitted conditional probabilities and durations use development outcomes only. [Recovery evidence](WP2A_DATA_RECOVERY.md)

Shared Pi functions provide the historical scales, a timestamped movement state and fitted conditional estimates. The state exposes phase, direction, origin, favorable extreme, confirmation time, signed displacement in basis points, strength in scale multiples, and age in elapsed minutes. It uses Pi's snapshot gate and decimal endpoint returns. A consumer can pass this state by reference to Carnac for interpretation, Joe for decision context and Ben for scoring. None of their active paths was modified. Outcomes and scores belong to the research driver. [Pi movement module](../midas_core/movement.py) · [Research driver](../research/wp2d3_movement.py)

**Literature basis.** Torben G. Andersen and Tim Bollerslev documented systematic intraday variation in equity and foreign-exchange return volatility in *Journal of Empirical Finance* 4 (1997), 115–158. The primary paper supports evaluating a clock-specific baseline. The rolling median, thresholds, duration cap and probability groups below are Midas research choices; the paper supplies no validation of their predictive value for SPY. [Authors' paper](https://public.econ.duke.edu/~boller/Published_Papers/joef_97.pdf)

## D3-M · Normal movement by Eastern time

Before each day, forecast absolute open-to-close movement of a five-minute block using the median absolute change across the six slots in its half-hour window on the preceding 20 sessions. The all-day baseline uses the same history pooled across clock times. Units are bp, where 1 bp = 0.01%. “Normal” is the **mean of historical median forecasts**; “observed” is the **mean absolute realized move**. Prediction quality is measured by paired absolute errors, not by equality of these two means. Each row has 258 development and 162 evaluation observations. Each clock forecast repeats for six blocks in a day.

| Window start ET | Development normal bp | Development observed bp | Evaluation normal bp | Evaluation observed bp |
|---|---:|---:|---:|---:|
| 9:30 | 6.36 [6.08, 6.67] | 7.81 [6.75, 8.97] | 7.23 [6.96, 7.49] | 9.25 [7.86, 10.79] |
| 10:00 | 4.20 [3.93, 4.48] | 6.15 [5.17, 7.30] | 6.53 [6.23, 6.82] | 7.47 [6.28, 8.83] |
| 10:30 | 4.27 [4.04, 4.54] | 6.12 [5.07, 7.34] | 6.04 [5.78, 6.28] | 7.14 [6.05, 8.31] |
| 11:00 | 3.83 [3.63, 4.05] | 4.97 [4.15, 5.98] | 4.75 [4.53, 4.95] | 6.38 [5.26, 7.56] |
| 11:30 | 3.47 [3.34, 3.61] | 4.81 [3.98, 5.75] | 3.99 [3.75, 4.24] | 4.64 [3.92, 5.40] |
| 12:00 | 3.00 [2.85, 3.16] | 4.27 [3.53, 5.09] | 3.23 [3.13, 3.32] | 4.06 [3.37, 4.86] |
| 12:30 | 3.11 [3.00, 3.22] | 4.25 [3.39, 5.42] | 3.26 [3.17, 3.34] | 4.06 [3.44, 4.76] |
| 13:00 | 3.11 [2.99, 3.24] | 4.75 [3.79, 5.92] | 3.59 [3.45, 3.73] | 4.20 [3.47, 5.06] |
| 13:30 | 2.77 [2.60, 2.95] | 4.44 [3.42, 5.67] | 3.44 [3.26, 3.62] | 3.75 [3.12, 4.46] |
| 14:00 | 2.52 [2.43, 2.61] | 4.08 [3.14, 5.23] | 2.40 [2.34, 2.46] | 3.43 [2.58, 4.42] |
| 14:30 | 2.62 [2.58, 2.67] | 3.91 [3.04, 4.97] | 2.89 [2.80, 2.97] | 3.75 [3.09, 4.44] |
| 15:00 | 2.56 [2.46, 2.67] | 3.98 [3.16, 4.91] | 3.09 [2.90, 3.27] | 3.72 [3.13, 4.37] |
| 15:30 | 3.27 [3.12, 3.41] | 4.82 [3.93, 5.82] | 4.10 [3.94, 4.24] | 5.09 [4.18, 6.10] |

| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |
|---|---:|---:|---:|---:|
| clock minus pooled MAE bp | 3354 | -0.08 [-0.11, -0.04] | 2106 | -0.15 [-0.21, -0.09] |

## D3-S · Trend, ordinary fluctuations and reversals

A session starts neutral. Until the completed close moves two clock scales from the opening anchor, observations are ordinary. Once a direction is confirmed, closes set a running favorable extreme. An adverse move under one scale stays within trend; one to less than two scales is a provisional pullback; two or more confirm a reversal at the current close. The new direction starts there. Returns are simple changes relative to the relevant anchor or extreme. A changing clock scale can change classification even at the same price. The label “reversal” identifies a completed threshold crossing and cannot establish that the following move will persist.

At evaluation timestamps, active states averaged 12.88 bp of absolute displacement from their recorded origin and 3.24 current scales of strength. Mean age since confirmation was 28.79 minutes. Age is sampled at active timestamps and therefore overrepresents long trends. WP2B's 9.20-minute figure measured the full length of same-sign block runs and has a different denominator. The low ordinary share reflects the state machine: after initial confirmation it stays directional until reset. It must not be read as evidence that 96.53% of blocks contained a meaningful new move.

| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |
|---|---:|---:|---:|---:|
| ordinary % | 3354 | 4.00 [2.74, 5.46] | 2106 | 3.47 [1.95, 5.18] |
| trend % | 3354 | 61.60 [59.30, 63.80] | 2106 | 62.39 [59.97, 64.48] |
| pullback % | 3354 | 17.89 [15.98, 19.77] | 2106 | 18.47 [16.19, 20.75] |
| reversal % | 3354 | 16.52 [14.37, 18.78] | 2106 | 15.67 [13.10, 18.38] |
| active absolute bp | 3220 | 11.07 [9.50, 12.63] | 2033 | 12.88 [11.01, 14.98] |
| active elapsed min | 3220 | 25.08 [20.87, 29.50] | 2033 | 28.79 [21.73, 37.36] |
| active signed bp | 3220 | 3.98 [1.68, 6.10] | 2033 | 3.01 [0.45, 5.77] |
| active strength multiples | 3220 | 3.44 [2.89, 4.00] | 2033 | 3.24 [2.75, 3.78] |

**Matched direction comparison.** At each eligible endpoint score next five-minute open-to-close direction and, separately, 15-minute close-to-close direction. Compare with WP2B's opposite prior-block sign and session VWAP side respectively. Zero predictor benchmarks abstain; flat outcomes stay in the denominator and count as misses. “Disagree” counts opposite predictions on matched timestamps. Hit, flat and disagreement are percentages; paired gains are percentage points. WP2B reported 52.63% for five-minute reversal and 51.46% for VWAP in evaluation on their original masks. The matched samples below account for our active-state filter, sampling clock and flat convention.

| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |
|---|---:|---:|---:|---:|
| 15m VWAP hit | 3091 | 50.63 [47.62, 53.43] | 1952 | 51.54 [49.04, 53.83] |
| 15m disagree | 3091 | 30.25 [27.60, 32.90] | 1952 | 30.89 [26.77, 35.07] |
| 15m flat | 3091 | 0.58 [0.29, 0.88] | 1952 | 0.46 [0.20, 0.77] |
| 15m paired gain | 3091 | -0.36 [-3.44, 2.90] | 1952 | -0.77 [-4.33, 2.84] |
| 15m trend hit | 3091 | 50.27 [47.77, 52.62] | 1952 | 50.77 [47.86, 53.56] |
| 5m disagree | 3149 | 66.88 [64.50, 69.22] | 1984 | 66.94 [64.31, 69.61] |
| 5m flat | 3149 | 0.89 [0.58, 1.20] | 1984 | 1.11 [0.66, 1.58] |
| 5m paired gain | 3149 | -2.70 [-5.23, -0.22] | 1984 | -3.38 [-6.44, -0.46] |
| 5m reversal hit | 3149 | 51.35 [49.89, 52.79] | 1984 | 52.92 [51.37, 54.50] |
| 5m trend hit | 3149 | 48.65 [47.05, 50.14] | 1984 | 49.55 [47.32, 51.75] |

## D3-E · Conditional continuation, exhaustion and duration

Exhaustion means the first confirmed reversal within the next 15 minutes. Remaining duration is elapsed time to that event, capped at 15; endpoints without a complete 15-minute follow-up are excluded. Continuation means the next five-minute block closes in the active direction. A continuation and a subsequent reversal can both occur within the same 15-minute window. Pullbacks that avoid reversal for 15 minutes can remain unresolved; their complement is not a verified recovery rate.

Development group means below are the frozen probability and duration forecasts. For example, a pullback gave a **49.56%** continuation forecast and a **59.37%** exhaustion forecast. In evaluation, 54.42% of its 373 eligible timestamps continued on the next block and 54.69% exhausted within 15 minutes. For the 1,579 other active timestamps, exhaustion was 38.25%. Pullbacks already lie closer to the reversal boundary by construction; the separation partly reflects that geometry.

| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |
|---|---:|---:|---:|---:|
| other active continues % | 2520 | 48.57 [46.86, 50.23] | 1579 | 48.20 [45.99, 50.37] |
| other active exhausts % | 2520 | 40.24 [35.08, 45.39] | 1579 | 38.25 [31.82, 44.93] |
| other active next flat % | 2520 | 0.91 [0.58, 1.28] | 1579 | 1.20 [0.68, 1.74] |
| other active remaining min | 2520 | 12.90 [12.55, 13.24] | 1579 | 13.02 [12.60, 13.43] |
| pooled continues % | 3091 | 48.75 [47.18, 50.26] | 1952 | 49.39 [47.02, 51.66] |
| pooled exhausts % | 3091 | 43.77 [39.20, 48.37] | 1952 | 41.39 [35.65, 47.36] |
| pooled next flat % | 3091 | 0.91 [0.59, 1.22] | 1952 | 1.13 [0.67, 1.60] |
| pooled remaining min | 3091 | 12.53 [12.21, 12.84] | 1952 | 12.70 [12.33, 13.05] |
| pullback continues % | 571 | 49.56 [45.67, 53.30] | 373 | 54.42 [48.92, 60.12] |
| pullback exhausts % | 571 | 59.37 [54.01, 64.97] | 373 | 54.69 [47.52, 62.32] |
| pullback next flat % | 571 | 0.88 [0.18, 1.65] | 373 | 0.80 [0.00, 1.70] |
| pullback remaining min | 571 | 10.88 [10.41, 11.33] | 373 | 11.33 [10.74, 11.86] |

**Predictive usefulness.** Compare development-fitted group forecasts against a single pooled development forecast at the same evaluation timestamps. Brier loss is the squared probability error; the table multiplies it by 10,000 to show small differences. “Paired” is conditional minus constant, so negative favors conditioning. The continuation improvement was only 0.000176 in raw Brier units. The exhaustion improvement interval included zero. Capped-duration error fell by 0.10 minutes (about six seconds), below the five-minute observation interval. Neither separation establishes actionable timing.

| Measure | Development N | Estimate [95% interval] | Evaluation N | Estimate [95% interval] |
|---|---:|---:|---:|---:|
| conditional continue Brier x 10000 | 0 | n/a | 1952 | 2498.26 [2492.82, 2503.69] |
| conditional duration MAE min | 0 | n/a | 1952 | 3.20 [3.05, 3.35] |
| conditional exhaust Brier x 10000 | 0 | n/a | 1952 | 2391.52 [2299.17, 2489.76] |
| constant continue Brier x 10000 | 0 | n/a | 1952 | 2500.02 [2494.14, 2505.70] |
| constant duration MAE min | 0 | n/a | 1952 | 3.30 [3.16, 3.44] |
| constant exhaust Brier x 10000 | 0 | n/a | 1952 | 2431.59 [2360.01, 2505.85] |
| paired continue Brier x 10000 | 0 | n/a | 1952 | -1.76 [-3.27, -0.18] |
| paired duration MAE min | 0 | n/a | 1952 | -0.10 [-0.14, -0.06] |
| paired exhaust Brier x 10000 | 0 | n/a | 1952 | -40.06 [-83.61, 5.81] |

## Uncertainty, limits and reproducibility

The brackets are pointwise 95% percentile intervals using WP2B's 3,000 whole-session bootstrap draws (seed 20261124), pooling eligible counts. The observation unit is a completed block or eligible decision timestamp; evaluation has only 27 sessions. Resampling preserves within-day clustering and overlapping forward labels. It does not capture all cross-day dependence from rolling scales, uncertainty in the fitted development forecasts, regime shifts or multiplicity. Small changes in loss should be judged on a fresh, frozen sample. Underlying OHLCV alone cannot establish executable option outcomes or isolate news effects.

Run from the repository root using the existing PremarketResearch Python environment:

~~~powershell
C:\PremarketResearch\.venv\Scripts\python.exe -B -m unittest discover -s research
C:\PremarketResearch\.venv\Scripts\python.exe -B research/wp2d3_movement.py C:\PremarketResearch\data\processed\WP2A_SPY_20261124\SPY_all.csv
~~~

All seven research tests passed, including four targeted synthetic tests covering threshold equality, recovery before reversal, downside symmetry, prefix invariance, missing slots, cutoff gates, rolling scale values and conditional means. Only aggregate results are published. Additional purchases totaled $0; electricity and attributable AI cost were not separately metered. Work ends at management review.
