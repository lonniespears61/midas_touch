# Time of day plus magnitude — exploratory result

Owner approved; preregistered in #11 comment 7902567825. Reused 96 early SPY sessions and original 64/32 chronological split, 37,080 regular-session closes verified by the existing DBN reader. The evaluation sessions have already been inspected, so this remains exploratory. Later reserved data unopened.

Frozen design: fixed 30-minute Eastern clock bins anchored at 09:30, using completed-bar end; signed net return and absolute path movement over eight completed minute changes grouped by training-only tertiles as in prior work. Clock-only, magnitude-only and joint (clock x magnitude) estimates each use 20 pooled prior-equivalent observations; unseen groups fall back to pooled. Primary 15-minute multiclass Brier; secondary magnitude MAE in basis points. Same eligible timestamps and horizons; no model tuning. These modeling choices are research definitions, not approved trading rules.

| Minutes | N | Pooled Brier | Magnitude Brier | Clock Brier | Joint Brier |
|---:|---:|---:|---:|---:|---:|
|1|12192|0.516959|0.517182|0.517720|0.519261|
|3|12128|0.507131|0.507596|0.508224|0.511178|
|5|12064|0.507459|0.507409|0.508346|0.509967|
|15|11744|0.504352|0.504652|0.507408|0.511939|
|30|11264|0.503830|0.504336|0.504321|0.510215|
|60|10304|0.502677|0.502624|0.501181|0.502139|

| Minutes | Pooled MAE | Magnitude MAE | Clock MAE | Joint MAE |
|---:|---:|---:|---:|---:|
|1|1.978025|1.916237|1.923543|1.899514|
|3|3.360406|3.253319|3.258243|3.221398|
|5|4.301948|4.143786|4.154178|4.100092|
|15|7.243110|6.960364|6.970341|6.856681|
|30|10.180159|9.951469|9.895835|9.911263|
|60|13.826073|13.538246|13.389338|13.488239|

Primary 15-minute joint magnitude MAE fell 5.34% versus pooled and 1.49% versus magnitude alone. Paired 95% intervals (joint minus comparator, 3000 whole-session bootstrap draws, seed 20261220): magnitude MAE vs pooled [-0.613750,-0.181471], vs magnitude [-0.156564,-0.055908], vs clock [-0.317293,0.065377] bp. The joint model improved on pooled and magnitude alone at 1/3/5/15 min with pointwise intervals excluding zero, but not reliably on clock alone; clock has lower point error at 30/60 min. At 15 minutes joint directional Brier was worse than pooled, magnitude and clock; paired intervals respectively [0.002106,0.013168], [0.002137,0.012555], [0.000903,0.008236]. No reliable directional advantage. Intervals are exploratory, not adjusted for repeated tests, cross-day dependence or training uncertainty.

Disposition: retain combined clock/magnitude as an exploratory movement-size candidate, with clock-only retained for comparison. Do not use the joint model for directional decisions. Proposed next directional experiment: evaluate recent trade volume relative to historical time-of-day volume and prior price movement, against price-only and clock-only references, with frozen definitions and past-only input availability. Volume is already present in owned OHLCV data, but has not been processed as a directional input in this workstream. Do not open reserved dates or claim profitability.

Verification: 13 targeted tests passed in isolated Linux research harness (3 new and 10 reused); actual 96-session evaluation completed. No full repository regression, Windows qualification or broker tests. From root run python -B -m unittest research.test_clock_magnitude_probability research.test_magnitude_probability research.test_sequence_probability research.test_probability_baseline; python -B -m research.clock_magnitude_probability /path/to/early-SPY-batch. No Codex, extra spending, live/paper trading or mechanical engine changes.
