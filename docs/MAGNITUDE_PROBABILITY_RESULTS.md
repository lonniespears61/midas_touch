# Price magnitude experiment — exploratory result
Owner-approved objective, preregistered in issue #11 comment 7902517431. Reused 96 verified early SPY sessions (37,080 regular-session minute closes), same 64 fit / 32 evaluation dates. The evaluation dates were already inspected in earlier experiments; this is not independent validation. The August–October reserve remains untouched.

Model: signed cumulative eight-minute endpoint change and sum of absolute one-minute returns, each split at training-only tertiles; nine joint groups, 20 fixed pooled prior-equivalent observations. Same horizons, same matched timestamps and targets as prior trials. No tuning on evaluation data. Primary 15-minute multiclass Brier score (lower better); secondary mean absolute error in forecasting absolute endpoint movement in bp. The mean predictor is kept for comparison with earlier trials, not claimed to be MAE-optimal.

| Minutes | N | Pooled Brier | Count Brier | Magnitude Brier | Pooled MAE bp | Count MAE bp | Magnitude MAE bp |
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|12192|0.516959|0.517705|0.517182|1.978025|1.971053|1.916237|
|3|12128|0.507131|0.508018|0.507596|3.360406|3.350057|3.253319|
|5|12064|0.507459|0.508347|0.507409|4.301948|4.289581|4.143786|
|15|11744|0.504352|0.505761|0.504652|7.243110|7.190787|6.960364|
|30|11264|0.503830|0.507288|0.504336|10.180159|10.132229|9.951469|
|60|10304|0.502677|0.504216|0.502624|13.826073|13.830989|13.538246|

At 15 minutes, magnitude MAE improved 3.90% versus pooled and 3.20% versus count. Paired day-bootstrap 95% intervals for differences (candidate minus reference): Brier vs pooled [-0.000470, 0.001033], vs count [-0.002862, 0.000510]; magnitude MAE vs pooled [-0.526824, -0.062963] bp, vs count [-0.446487, -0.030762] bp. All six directional intervals vs pooled contain zero. All six magnitude point estimates beat pooled; magnitude intervals vs both pooled and count exclude zero at 1,3,5,15 min, not 30/60 min. Pointwise 3000 whole-day bootstrap, no multiplicity correction or cross-day/training uncertainty claim.

Disposition: retain magnitude as an exploratory forecast input; directional advantage remains RED. No evidence of profitability. Proposed next candidate: condition probabilities on time-of-day and recent magnitude jointly, compare to time-of-day alone and magnitude alone before looking at later evaluation. Independent validation required. Do not activate a strategy.

Verified in isolated Linux harness: 10 targeted tests passed (3 new, 7 reused), full 96-session run succeeded with existing manifest reader and exact reused numerical helpers. No full repository regression, Windows test or broker execution. Reproduce from repository root: python -B -m unittest research.test_magnitude_probability research.test_sequence_probability research.test_probability_baseline; python -B -m research.magnitude_probability /path/to/early-SPY-batch. No additional purchases or Codex usage. Raw data not committed. Only research branch changed.
