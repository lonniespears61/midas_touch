# Early SPY probability baseline — actual data run

December 20, 2026 (owner local date). Supersedes the data-access limitation of PROBABILITY_BASELINE.md for the alternate early SPY dataset. No original March–July CSV reconstruction attempted: the owner's Google Drive contains a much smaller SPY-only batch, permitting this first empirical run without transferring the 2.18 GB market-wide archive.

**Data processing GREEN for this batch.** Retrieved all 96 daily EQUS.MINI OHLCV-1m DBN files from the Drive backup of job EQUS-20261126-FYGVDRBPGA, October 29, 2025 through March 18, 2026. Verified all 96 compressed file sizes and SHA-256 plus metadata against provider manifest; manifest SHA256 4eaad0a46c433929022048d88aacabff1486d0bb57218b0bf0c7b43fe065b8d1. Applied existing WP2A fixed DBN v1 record layout and provider/publisher/instrument identity (95/15144), with Linux libzstd and calendar schedule. Verified exact contiguous XNYS regular-session coverage, excluding post-close records on shortened sessions. 37,080 unique regular-session minutes. No price payload or provider manifest committed. August–October reserved evaluation untouched. The original 90-session CSV is still not retrieved.

**Calculator GREEN as an offline research tool; directional prediction advantage RED.** Reused the exact tested probability_baseline.py (blob 4d921b97710a263f2f65a59400ce5856ed89d3dd) and original WP2B numerical forward kernel/constants, with isolated Linux harness. Four synthetic tests passed again. No full repository regression, Windows qualification, live or broker tests. Fit on first 64 sessions (2025-10-29 to 2026-01-30), evaluate on last 32 (2026-02-02 to 2026-03-18); split set before scoring. Pattern counts 5 positive, 3 negative, 0 unchanged close-to-close moves over eight completed minute intervals, independent of sequence. Forecasts refer to exact future minute closes, not intrabar direction or option P&L.

| Minutes | Fit N | Up % | Down % | Flat % | Mean up bp | Mean down magnitude bp | Evaluation N | Actual up % | Actual down % | Actual flat % |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1|4407|49.421|48.559|2.020|2.180|2.328|2264|47.394|50.883|1.723|
|3|4392|50.182|48.611|1.207|3.789|4.031|2243|48.239|51.092|0.669|
|5|4372|49.451|49.703|0.846|4.875|5.076|2223|48.628|50.652|0.720|
|15|4272|50.187|49.064|0.749|8.217|8.570|2142|48.179|51.401|0.420|
|30|4103|51.572|48.087|0.341|10.885|12.266|2058|46.744|52.915|0.340|
|60|3783|51.546|48.084|0.370|15.363|17.402|1888|49.947|50.000|0.053|

All patterns, matched comparison with unconditional historical probabilities at identical evaluation timestamps. Multiclass Brier score uses sum of squared errors across three classes (lower better). Magnitude is mean absolute error in bp on predicted absolute endpoint change. No unseen-group abstentions in this sample.

| Horizon | Matched N | Pattern Brier | Pooled Brier | Pattern magnitude MAE | Pooled magnitude MAE |
|---:|---:|---:|---:|---:|---:|
|1|12192|0.517705|0.516959|1.971053|1.978025|
|3|12128|0.508018|0.507131|3.350057|3.360406|
|5|12064|0.508347|0.507459|4.289581|4.301948|
|15|11744|0.505761|0.504352|7.190787|7.243110|
|30|11264|0.507288|0.503830|10.132229|10.180159|
|60|10304|0.504216|0.502677|13.830989|13.826073|

**Decision:** reject this pattern-count model as a directional advantage on this comparison: worse Brier score at all six horizons. Small magnitude improvements are descriptive only. Observations overlap; no claim of statistical significance, prospective calibration or profitability. Do not cherry-pick winning horizons or tune on these evaluation outcomes. Continue research using development-only sequence/time features; freeze method before separate validation. This comparison is retrospective, not independent validation, because full prior exposure cannot be certified. No strategy decisions or mechanical engine changes.

Reproduce from repository root in Linux environment with NumPy, exchange_calendars and libzstd installed: `python -B -m research.early_spy_evaluation /path/to/early-SPY-batch`. Run with assertions enabled. Uses bounded single-file decompression for the verified small DBN files; not a general reader for the larger archive. Test using `python -B -m unittest research.test_probability_baseline`. Additional spending $0; no Codex used.
