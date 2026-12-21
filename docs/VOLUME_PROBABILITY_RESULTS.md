# Relative trading volume — exploratory results

Owner-approved experiment registered in issue #11 comment 7902629844 before scoring. Same 96 early SPY sessions, 37,080 regular-session closes, 64 training / 32 previously inspected evaluation sessions. Later reserved data untouched. Opt-in reader returns aligned positive traded-share volume from the same verified OHLCV records; old close-only interface preserved. Volume is unsigned, venue-feed-specific activity, not buy/sell aggressor imbalance.

Fixed method: sum eight completed bar volumes ending at the decision; divide by the median equivalent sum at the exact session minute over training days only. Divide the relative volume into training tertiles, compare volume-only and its joint grouping with existing nine price-magnitude groups. All conditional forecasts use 20 pooled prior-equivalent observations; unseen groups fall back to pooled. Compare matched pooled, price magnitude, clock, clock+magnitude, relative volume and volume+magnitude models. Primary 15-minute multiclass Brier difference versus magnitude alone; secondary absolute endpoint movement MAE in bp. No threshold tuning; training-only reference held fixed through evaluation.

## Direction probability error (multiclass Brier, lower better)
| Minutes | N | Pooled | Magnitude | Clock | Clock+magnitude | Volume | Volume+magnitude |
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|12192|0.516959|0.517182|0.517720|0.519261|0.516925|0.517302|
|3|12128|0.507131|0.507596|0.508224|0.511178|0.507271|0.507874|
|5|12064|0.507459|0.507409|0.508346|0.509967|0.507708|0.507536|
|15|11744|0.504352|0.504652|0.507408|0.511939|0.504422|0.506575|
|30|11264|0.503830|0.504336|0.504321|0.510215|0.503690|0.505345|
|60|10304|0.502677|0.502624|0.501181|0.502139|0.504464|0.506050|

## Absolute movement error (MAE in basis points, lower better)
| Minutes | Pooled | Magnitude | Clock | Clock+magnitude | Volume | Volume+magnitude |
|---:|---:|---:|---:|---:|---:|---:|
|1|1.978025|1.916237|1.923543|1.899514|1.979557|1.916948|
|3|3.360406|3.253319|3.258243|3.221398|3.356825|3.255366|
|5|4.301948|4.143786|4.154178|4.100092|4.286994|4.136348|
|15|7.243110|6.960364|6.970341|6.856681|7.272639|7.002243|
|30|10.180159|9.951469|9.895835|9.911263|10.303752|10.073721|
|60|13.826073|13.538246|13.389338|13.488239|14.046260|13.685382|

At 15 minutes, adding relative volume to price magnitude worsened Brier by 0.001923; paired 95% whole-session bootstrap interval [0.000651,0.003206]. Absolute-movement MAE increased 0.041879 bp, interval [-0.003893,0.084389], not a reliable improvement. The joint model worsened directional Brier versus magnitude at every horizon, with pointwise intervals excluding zero at 15/30/60 minutes. Volume-only does not demonstrate useful directional improvement versus pooled. Clock+magnitude remains better for magnitude at 15 minutes (6.856681 bp). Bootstrap uses the existing 3000 session draws and fixed seed, not multiplicity-adjusted or a correction for prior exposure, cross-day dependence or training uncertainty. These results are exploratory, not independent validation or proof of profitability.

Disposition: reject this particular relative-volume candidate for incremental predictive value; retain clock and magnitude as exploratory size predictors. Directional advantage RED. Next proposed objective: test current price's position within the recent high-low range, and session VWAP displacement, against simple references. These measure price location rather than just direction, magnitude or unsigned volume. Freeze method before scoring; do not open reserved dates. No strategy or trading changes.

Verification: actual Linux harness executed 16 targeted tests (3 new, 13 reused) successfully, then completed all six horizons on 96 verified files. Prior reference metrics reproduced. No full repository regression, Windows or broker test. Reproduce from repository root: python -B -m unittest research.test_probability_baseline research.test_sequence_probability research.test_magnitude_probability research.test_clock_magnitude_probability research.test_volume_probability; python -B -m research.volume_probability /path/to/early-SPY-batch. No additional spending, Codex or licensed raw data committed.
