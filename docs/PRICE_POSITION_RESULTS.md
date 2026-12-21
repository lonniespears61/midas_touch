# Recent price range and session VWAP — exploratory results

Registered before calculation in issue #11 comment 7902691639. Same verified 96 early SPY sessions (37,080 regular-session bars), original 64/32 split. Later reserve untouched. Evaluation previously inspected; not independent validation.

Current close within last 20 completed minute bars' high-low range (fixed thirds, midpoint for zero width); cumulative typical-price session VWAP displacement in bp (training-only tertiles). Bar-based VWAP is an approximation, not true trade-by-trade VWAP. Individual and joint groups use 20 pooled prior-equivalent observations, unknown groups pooled. Baselines refitted on the same 20-bar warm-up; earlier shorter warm-up scores are not directly comparable. Primary 15-minute multiclass Brier; secondary absolute movement MAE, both lower better.

| Minutes | N | Pooled Brier | Magnitude | Clock+magnitude | Range | VWAP | Range+VWAP |
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|11840|0.517385|0.517688|0.519808|0.517431|0.517326|0.517469|
|3|11776|0.507137|0.507513|0.511203|0.507187|0.507249|0.507382|
|5|11712|0.507410|0.507390|0.509468|0.507508|0.507573|0.508050|
|15|11392|0.504410|0.504746|0.512193|0.504461|0.504260|0.504800|
|30|10912|0.503827|0.504213|0.510307|0.503770|0.503489|0.503726|
|60|9952|0.502664|0.502553|0.502939|0.502980|0.501196|0.502472|

| Minutes | Pooled MAE | Magnitude | Clock+magnitude | Range | VWAP | Range+VWAP |
|---:|---:|---:|---:|---:|---:|---:|
|1|1.931694|1.875149|1.863225|1.929353|1.926445|1.928507|
|3|3.282506|3.181133|3.155520|3.280103|3.273184|3.273872|
|5|4.213931|4.065283|4.035218|4.206220|4.204038|4.202795|
|15|7.090748|6.829838|6.766539|7.079136|7.072241|7.066817|
|30|9.876707|9.730556|9.713065|9.870383|9.843735|9.865456|
|60|13.406575|13.283798|13.279800|13.406841|13.438786|13.471726|

15m joint Brier vs pooled +0.000390, paired session-bootstrap 95% interval [-0.001193,0.001871]. Joint magnitude MAE vs pooled -0.023931bp, interval [-0.160222,0.121090]; vs clock+magnitude +0.300278bp, interval [0.155472,0.458611]. VWAP alone slightly improves some point estimates, not independently validated or separately uncertainty-tested. No directional advantage established. Pointwise 3,000 session bootstrap, no multiplicity/cross-day/training uncertainty correction. Retain clock/magnitude size forecast as exploratory.

Verification: completed historical run in isolated Linux harness; 19 targeted tests passed on repeat execution. No full repository regression, Windows or broker qualification. Reproduce: python -B -m research.price_position_probability /path/to/early-SPY-batch ; python -B -m unittest research.test_price_position_probability research.test_volume_probability research.test_clock_magnitude_probability research.test_magnitude_probability research.test_sequence_probability research.test_probability_baseline. No additional spending, Codex, or operational changes.

Owner interruption requested review of external market probability research. See MARKET_PROBABILITY_LITERATURE.md before choosing another experiment.
