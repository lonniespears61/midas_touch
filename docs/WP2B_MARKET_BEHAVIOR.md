# WP2B · Historical SPY market behavior

**Management decision, November 24, 2026.** Retain the simple baselines for subsequent research. Across 27 chronological evaluation sessions, SPY moved an average of 8.45 basis points in absolute terms over 15 minutes, while its mean signed move was −0.08 bp. Consecutive directional five-minute blocks reversed 52.63% of the time. These observations describe the underlying ETF. No independently validated directional advantage emerged.

## Evidence and design

The input was the verified 42,774-row WP2A export. This study reuses its instrument mapping, calendar, gap audit and exact-price recovery, and checks the full CSV hash before analysis. All 35,100 regular-session minutes are present. Each group must have 390 consecutive one-minute bar ends. The file also covers 5,755 premarket minutes and 1,919 after-hours minutes. After-hours bars are outside these outcomes. [Recovery report](WP2A_DATA_RECOVERY.md) · Resource inventory (internal project record) · [Master plan](MASTER_PROJECT_PLAN.md)

The first 63 dates form development and the last 27 evaluation, matching the prior 70/30 chronological design. PremarketResearch previously examined stock-day outcomes across these dates, including the earlier holdout. WP2A also verified prices across the full span. We retained their date boundary and excluded prior outcome/feature tables from the inputs. All results below are exploratory. Independent validation requires freezing the definitions and recording outcomes on dates outside this archive.

**Clock and magnitude.** At each completed regular bar end, measure 10,000 × (future close / current close − 1) at the exact requested wall-clock horizon. One basis point (bp) equals 0.01%. The absolute value measures magnitude, and “Up” is the fraction strictly positive, including unchanged outcomes in its denominator. Use only horizons ending in the same session. Signals use information through the current completed bar, and each session starts with empty indicator history. Actual data-delivery latency and execution prices are unknown.

**Trend, duration and reversals.** Partition 09:30–16:00 ET into 78 disjoint five-minute blocks. Assign the sign of last close minus first open. Given a nonflat block, classify the next block as same sign, opposite sign or flat. Duration is five times the length of a consecutive same-sign run. A flat block or the session boundary ends a run. First and last runs can be truncated. These definitions count even very small moves and do not describe the order of intrabar highs and lows. A large daily move is a regular open-to-close change of at least +100 or at most −100 bp. Overnight returns are outside that definition.

**Premarket.** For each 09:30 open, measure minutes since the end of the last observed premarket bar. Accept its close for the gap calculation only if at most five minutes old. Compare the open with that close, keeping exact zero gaps in the signed and absolute means. For nonzero gaps, “extends” means the move from the open to the close of the 09:44 bar has the same sign as the gap. No empty minutes were filled. This measures the transition across the open, with unequal observation ages and potential selection by activity.

**Individual indicators.** Use completed one-minute inputs and a single 15-minute outcome for every candidate. Score nonzero predictions against the sign of the forward return. For an apples-to-apples comparison each row excludes flat outcomes, unavailable or neutral signals, and flat trailing five-minute returns. Always-up and trailing-five-minute close direction receive exactly the same timestamps. The final column is the paired hit-rate difference versus trailing direction. Coverage varies by rule. For magnitude-only features, compare mean absolute forward moves with the condition present and absent after warm-up.

| Candidate | Fixed definition for this study |
|---|---|
| Jones slope | Direction of five-close least-squares slope when its absolute value exceeds 0.0002 times the window mean. |
| VWAP side | Sign of close minus running session VWAP, using typical price (high + low + close)/3 weighted by bar volume. |
| Breakout and outside Bollinger | Separately follow a close beyond the previous 20 highs/lows, or beyond the current 20-close mean ± two population standard deviations. |
| BOAZ EMA stack | Follow strictly ordered EMA 9/21/50/100/200 once all exist. Mixed stacks abstain. |
| MACD histogram and change | Separately follow the sign of the 12/26/9 histogram and the sign of its one-bar change. Use the existing BOAZ SMA-seeded EMA and MACD calculations. |
| BOAZ widening bands | When normalized 20-close band width increases from five bars earlier, follow the change in its middle band. Sample standard deviation and a positive prior width match the original direction vote. |
| Relative volume and width | Separately flag volume above the previous 20-bar mean and normalized band width above its value five bars ago. Score magnitude only. |

The research implementation uses full specified windows. Timestamp-by-timestamp prefix tests and parity checks against the repository BOAZ implementation use synthetic data. The existing majority vote, multi-timeframe agreement, threshold optimization, news and option fields are outside this single-indicator comparison. [Jones logic](../agents/02-mr-jones/jones.py) · [BOAZ calculations](../agents/02-mr-jones/boaz_candidates.py)

**Uncertainty.** Each bracket is a pointwise 95% percentile interval from 3,000 resamples of whole sessions within the split, seed 20261124. Pool numerators and denominators on each draw. This keeps overlapping horizons, serial patterns and correlated signals within each day together. It assumes exchangeable days and does not correct for across-day regimes or multiple comparisons. N counts eligible windows, pairs, runs or days as appropriate. With zero events the empirical bootstrap degenerates: for zero large moves in 27 days the one-sided exact 95% binomial upper bound is 10.5%, assuming independent days.

### Development, 2026-03-19 through 2026-06-17

| Horizon (min) | N | Signed bp | Absolute bp | Up % |
|---:|---:|---:|---:|---:|
| 1 | 24507 | 0.02 [-0.03, 0.06] | 2.38 [2.14, 2.63] | 49.84 [49.25, 50.41] |
| 3 | 24381 | 0.05 [-0.08, 0.18] | 4.11 [3.69, 4.56] | 50.71 [49.58, 51.77] |
| 5 | 24255 | 0.09 [-0.12, 0.30] | 5.32 [4.75, 5.92] | 50.93 [49.56, 52.25] |
| 15 | 23625 | 0.28 [-0.39, 0.93] | 9.07 [8.10, 10.16] | 52.11 [49.77, 54.43] |
| 30 | 22680 | 0.46 [-0.89, 1.76] | 12.57 [11.19, 14.11] | 53.24 [49.68, 56.78] |
| 60 | 20790 | 0.63 [-2.14, 3.23] | 18.22 [15.92, 20.64] | 53.61 [48.86, 58.47] |

| Behavior | N | Estimate [95% interval] |
|---|---:|---:|
| continue | 4810 | 48.09 [46.74, 49.45] |
| reverse | 4810 | 51.04 [49.67, 52.43] |
| flat | 4810 | 0.87 [0.64, 1.13] |
| run minutes | 2559 | 9.52 [9.28, 9.77] |
| large up | 63 | 6.35 [1.59, 12.70] |
| large down | 63 | 11.11 [4.76, 19.05] |
| absolute day bp | 63 | 54.84 [44.31, 66.52] |
| premarket lag min | 63 | 1.94 [1.14, 2.87] |
| pre to open abs bp | 55 | 2.08 [1.61, 2.59] |
| pre to open signed bp | 55 | 0.46 [-0.26, 1.21] |
| gap extends at 09:45 | 53 | 54.72 [41.51, 68.00] |

| Magnitude feature | On N | On mean absolute bp | Off N | Off mean absolute bp |
|---|---:|---:|---:|---:|
| Volume above prior 20 mean | 8887 | 8.84 [7.87, 9.89] | 13478 | 8.72 [7.72, 9.86] |
| BOAZ width rising | 10519 | 8.78 [7.83, 9.82] | 11594 | 8.73 [7.71, 9.91] |

| Single indicator | Matched N | Hit % | Always up % | Trailing direction % | Difference vs trailing (pp) |
|---|---:|---:|---:|---:|---:|
| Jones slope | 4006 | 47.35 [45.53, 49.34] | 52.70 [49.55, 56.04] | 47.25 [45.25, 49.35] | 0.10 [-0.35, 0.57] |
| VWAP side | 22997 | 51.61 [49.44, 53.89] | 52.35 [49.88, 54.72] | 49.36 [48.40, 50.32] | 2.25 [-0.00, 4.57] |
| 20-bar breakout | 2902 | 47.69 [44.99, 50.32] | 54.00 [51.19, 56.91] | 47.69 [44.99, 50.32] | 0.00 [0.00, 0.00] |
| Outside Bollinger | 2477 | 48.53 [45.92, 51.21] | 53.77 [50.45, 57.07] | 48.53 [45.92, 51.21] | 0.00 [0.00, 0.00] |
| BOAZ EMA stack | 5515 | 53.42 [48.71, 57.92] | 50.99 [46.10, 55.94] | 50.28 [48.19, 52.29] | 3.14 [-0.74, 6.77] |
| MACD histogram | 21246 | 49.02 [47.39, 50.72] | 51.77 [49.22, 54.30] | 49.45 [48.44, 50.45] | -0.43 [-1.86, 1.08] |
| MACD change | 21183 | 50.24 [49.35, 51.15] | 51.76 [49.20, 54.30] | 49.47 [48.45, 50.48] | 0.77 [-0.45, 2.01] |
| BOAZ widening bands | 10394 | 49.66 [47.65, 51.80] | 53.17 [50.18, 56.05] | 49.79 [48.21, 51.33] | -0.13 [-1.54, 1.30] |

### Evaluation, 2026-06-18 through 2026-07-28

| Horizon (min) | N | Signed bp | Absolute bp | Up % |
|---:|---:|---:|---:|---:|
| 1 | 10503 | -0.01 [-0.05, 0.03] | 2.22 [2.01, 2.44] | 48.64 [47.87, 49.32] |
| 3 | 10449 | -0.01 [-0.13, 0.12] | 3.92 [3.51, 4.37] | 49.22 [48.05, 50.43] |
| 5 | 10395 | -0.00 [-0.22, 0.21] | 5.07 [4.52, 5.69] | 49.75 [48.35, 51.22] |
| 15 | 10125 | -0.08 [-0.79, 0.59] | 8.45 [7.53, 9.46] | 49.79 [46.98, 52.79] |
| 30 | 9720 | -0.28 [-1.68, 1.03] | 12.05 [10.62, 13.54] | 50.68 [45.99, 55.59] |
| 60 | 8910 | -0.96 [-3.88, 1.83] | 16.77 [14.77, 18.77] | 49.16 [42.21, 56.34] |

| Behavior | N | Estimate [95% interval] |
|---|---:|---:|
| continue | 2054 | 46.25 [44.74, 47.79] |
| reverse | 2054 | 52.63 [51.03, 54.20] |
| flat | 2054 | 1.12 [0.68, 1.56] |
| run minutes | 1131 | 9.20 [8.95, 9.46] |
| large up | 27 | 0.00 [0.00, 0.00] |
| large down | 27 | 0.00 [0.00, 0.00] |
| absolute day bp | 27 | 31.88 [23.44, 41.02] |
| premarket lag min | 27 | 1.48 [0.52, 2.93] |
| pre to open abs bp | 26 | 2.12 [1.34, 3.03] |
| pre to open signed bp | 26 | 0.25 [-0.96, 1.40] |
| gap extends at 09:45 | 24 | 70.83 [52.17, 88.00] |

| Magnitude feature | On N | On mean absolute bp | Off N | Off mean absolute bp |
|---|---:|---:|---:|---:|
| Volume above prior 20 mean | 3878 | 7.99 [7.14, 8.89] | 5707 | 7.98 [7.11, 8.92] |
| BOAZ width rising | 4521 | 8.07 [7.18, 9.05] | 4956 | 7.73 [6.91, 8.60] |

| Single indicator | Matched N | Hit % | Always up % | Trailing direction % | Difference vs trailing (pp) |
|---|---:|---:|---:|---:|---:|
| Jones slope | 1668 | 51.50 [47.85, 55.50] | 50.48 [46.94, 54.83] | 51.02 [47.41, 55.06] | 0.48 [0.06, 0.87] |
| VWAP side | 9885 | 51.46 [49.25, 53.63] | 50.02 [47.18, 53.03] | 49.09 [47.71, 50.63] | 2.37 [-0.53, 5.05] |
| 20-bar breakout | 1245 | 51.97 [47.55, 56.07] | 46.02 [42.79, 49.13] | 51.97 [47.55, 56.07] | 0.00 [0.00, 0.00] |
| Outside Bollinger | 949 | 51.21 [45.48, 56.72] | 44.99 [41.27, 48.75] | 51.21 [45.48, 56.72] | 0.00 [0.00, 0.00] |
| BOAZ EMA stack | 2230 | 47.76 [42.21, 52.96] | 48.30 [43.34, 52.83] | 46.64 [43.38, 49.57] | 1.12 [-3.70, 5.73] |
| MACD histogram | 9132 | 50.79 [48.56, 53.03] | 49.41 [46.31, 52.60] | 48.82 [47.59, 50.19] | 1.97 [0.37, 3.50] |
| MACD change | 9105 | 48.84 [47.21, 50.52] | 49.45 [46.33, 52.68] | 48.76 [47.54, 50.13] | 0.08 [-1.38, 1.60] |
| BOAZ widening bands | 4476 | 51.74 [48.75, 54.60] | 48.21 [44.80, 51.65] | 50.22 [47.69, 52.71] | 1.52 [-0.80, 3.91] |

## Candidates for management review

- **VWAP side** is a simple rule to freeze for a new sample. When the latest completed one-minute close is above session VWAP, forecast an up move over the next 15 minutes. Below it, forecast down. Abstain on equality. It gained 2.25 percentage points over trailing direction in development and 2.37 in evaluation. The evaluation interval for the paired gain spans −0.53 to +5.05 points, and always-up scored higher during development.
- **Five-minute reversal** provides a second simple prospective benchmark. At each nonflat completed five-minute block, forecast the opposite direction for the next disjoint block and count flats as misses. It hit 51.04% in development and 52.63% in evaluation. The 9.20-minute mean evaluation run is specific to this block definition. Neither number measures an executable return.
- **Premarket gap extension** merits more observations before a rule decision. A fresh nonzero gap extended through 09:45 on 17 of 24 eligible evaluation days, versus 29 of 53 development days. Both the small denominator and the freshness filter matter.
- **Retain the other indicators as comparisons.** MACD histogram's paired gain changed sign across splits. The EMA stack hit rate dropped from 53.42% to 47.76%. Breakouts produced the same accuracy as trailing direction on their eligible timestamps. Above-average volume barely separated subsequent absolute moves. Four large up days and seven large down days in development compared with zero of either in evaluation illustrate how much the market environment changed. These results provide no basis for activating a strategy or inferring options profitability.

## Reproduction and cost

From the repository root in PowerShell, run the following with the existing local research environment. The script prints aggregate tables and requires the exact WP2A input. The synthetic tests need no licensed data.

~~~powershell
C:\PremarketResearch\.venv\Scripts\python.exe -B -m unittest discover -s research -p test_wp2b_baseline.py
C:\PremarketResearch\.venv\Scripts\python.exe -B research/wp2b_baseline.py C:\PremarketResearch\data\processed\WP2A_SPY_20261124\SPY_all.csv
~~~

Only aggregate results, research code and three targeted tests are included in Git. The calculations used local Python and NumPy. Additional data, software and service purchases totaled $0. Compute, electricity and attributable AI usage have no separate dollar measurement. Trading rules remain subject to management review.
