# Ordered movement probability: exploratory result
Owner local date December 20, 2026. Preregistered in issue #11 comment 7902461779. Uses exact existing early SPY reader and verified manifest, 96 sessions / 37,080 minute closes; unchanged split (64 fit through January 30, 2026, 32 evaluation February 2–March 18). Evaluation dates already inspected during previous trial, so this is exploratory, not independent validation. Later reserve remains sealed.

Compared exact ordered eight-move sequences (including unchanged movements) with their unordered counts and unconditional frequencies, using 20 fixed prior-equivalent observations from the matching count distribution. This modeling choice was made before the run, not optimized; rare/unseen sequences fall back toward their parent, unknown counts to pooled. No trade instructions, price threshold optimization, or strategy. Primary horizon 15 minutes, all other horizons secondary. Matched samples include fallback predictions.

## Results
Multiclass Brier score (lower is better).

| Horizon (min) | N | Pooled | Count | Sequence | Sequence minus count, 95% paired day-bootstrap interval |
|---:|---:|---:|---:|---:|---:|
|1|12192|0.516959|0.517705|0.521539|[0.002567, 0.005150]|
|3|12128|0.507131|0.508018|0.510693|[0.000721, 0.004530]|
|5|12064|0.507459|0.508347|0.511319|[0.001285, 0.004722]|
|15|11744|0.504352|0.505761|0.509344|[0.001626, 0.005560]|
|30|11264|0.503830|0.507288|0.509388|[0.000180, 0.004149]|
|60|10304|0.502677|0.504216|0.507214|[0.000247, 0.005638]|

Magnitude MAE (basis points).

| Horizon | Pooled | Count | Sequence |
|---:|---:|---:|---:|
|1|1.978025|1.971053|1.976045|
|3|3.360406|3.350057|3.364153|
|5|4.301948|4.289581|4.295806|
|15|7.243110|7.190787|7.228319|
|30|10.180159|10.132229|10.167188|
|60|13.826073|13.830989|13.856913|

At the primary 15-minute horizon there were 1,479 distinct fitted sequences and 139/11,744 unseen-sequence evaluation timestamps; their fallback is included. Paired 95% session-bootstrap interval for sequence minus pooled Brier: [0.002261, 0.007878]. Sequence minus count magnitude MAE: [0.022067,0.052736] bp. Pointwise intervals use 3,000 whole-day resamples, seed 20261220. Not a correction for repeated testing, cross-day dependence, or training-estimation uncertainty.

**Disposition:** RED for directional advantage. This particular ordered frequency estimator worsened probability error at every horizon versus both comparators; it also worsened magnitude MAE versus count at every horizon. Does not establish that all sequences lack information. Reject this implementation as an advantage rather than searching its apparent best groups. Candidate next objective: test actual size of moves (signed cumulative return and absolute movement) separately from direction counts/order, using predeclared features and past-only fitting. No decision to trade or claim of profitable results.

## Verification
Actual Linux execution using original raw data and NumPy, seven targeted tests passed (three sequence and four prior baseline) in isolated harness using original WP2B forward kernel/constants. No complete repo regression or Windows execution. Reproduce from root: python -B -m unittest research.test_sequence_probability research.test_probability_baseline; python -B -m research.sequence_probability /path/to/early-SPY-batch. No Codex, additional purchases, broker activity, reserved outcome access or mechanical engine modifications. Only research code and aggregates committed.
