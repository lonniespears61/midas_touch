# Published SPY intraday momentum: local reproduction attempt

Owner approved; preregistered issue #11 comment 7902811243. Gao, Han, Li and Zhou (2018), Market intraday momentum, Journal of Financial Economics 129(2), 394–414, https://doi.org/10.1016/j.jfineco.2018.05.009, reports a positive relation between the SPY return from the previous day's close to 10:00 ET and the return over 15:30–16:00, with 1.4% out-of-sample R² for the opening-only predictor in their 1993–2013 sample. This is a small contemporary-sample reproduction attempt, not an exact replication of their data, rolling estimation, or execution model.

## Frozen method
Existing 96 early SPY sessions / 37,080 regular-session minute closes, SHA-256-verified DBN reader. Preserve original 64/32 date split; first day lacks preceding close, two current shortened days excluded, their closes remain eligible as prior closes. Thus 61 training days Oct 30 2025–Jan 30 2026 and 32 evaluation days Feb 2–Mar 18 2026. Last regular minute close proxies official close; raw prices are not dividend adjusted, and data delivery latency is unknown. No reserved data opened. Prior evaluation inspected in earlier trials; exploratory only.

OLS with intercept, fixed training fit, opening return in bp as sole predictor, final half-hour endpoint return as target. Compare against fixed training historical mean, and report literal opening-sign continuation. Probability extension uses direction of opening return (up/down/unchanged), fixed 20 pooled pseudo-observations, same existing frequency/magnitude calculator. Unseen category falls back to pooled. One daily observation; no tuning.

## Results

| Measure | Opening-return model | Unconditional historical baseline |
|---|---:|---:|
| Return prediction MSE (bp²) | 351.128760 | 287.164675 |
| OLS direction hits | 17/32 | 16/32 |
| Three-class Brier | 0.535881 | 0.554152 |
| Magnitude MAE (bp) | 7.442212 | 7.460116 |

OLS intercept -2.296883 bp, slope -0.111928 (opposite sign to published momentum), relative evaluation R² -22.2744%. Literal same-direction momentum occurred 14/32 (43.75%); evaluation 16 up, 16 down, 0 unchanged. Brier paired difference -0.018271, 95% day-bootstrap interval [-0.071960,0.036678]; magnitude MAE difference -0.017904 bp, interval [-0.466310,0.428875]. 3000 resamples of evaluation days, not adjusted for serial dependence, estimation uncertainty, or multiplicity. Direction probabilities modestly improve point score but uncertainty encompasses no improvement; do not claim a reversal rule from negative slope.

Training-fitted three-outcome probabilities (up/down/unchanged):

| Opening return | Training N | Up | Down | Unchanged |
|---|---:|---:|---:|---:|
| Positive | 36 | 25.9953% | 71.6335% | 2.3712% |
| Negative | 25 | 41.2386% | 58.0328% | 0.7286% |
| Pooled | 61 | 32.7869% | 65.5738% | 1.6393% |

Disposition: no reliable directional advantage established. Published positive momentum not reproduced in this short sample; no claim that it is invalid generally. Next proposed objective: inventory existing timestamped bid/ask price and size fields and quote histories for order imbalance, distinguishing price-quote access from historical depth, with no purchase or broker/runtime activation. Signed queue imbalance is not unsigned trade volume. See MARKET_PROBABILITY_LITERATURE.md. No strategy authorization or execution.

Verification: actual run on all 96 verified files in isolated Linux harness, 22 targeted tests passed (19 previous, 3 new). No full repo regression or Windows qualification. From root: python -B -m research.intraday_momentum /path/to/early-SPY-batch and python -B -m unittest research.test_intraday_momentum. No additional spend, Codex, raw-data commit or mechanical-engine change.
