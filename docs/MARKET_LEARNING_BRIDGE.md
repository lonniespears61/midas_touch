# Market Data Service to Pi/Ben — first read-only bridge

This increment consumes the known SQLite captures journal from
research/webull_evidence.py (SPY US_ETF history rows) without another provider
connection or any modifications to collector files. It verifies completed
regular-session OHLCV and uses the original provider bar timestamp plus actual
capture receipt. The source is opened SQLite read-only. The evidence and
rolling-learning checkpoint use a separate private local database.

The existing collector prototype labels captures received_unverified. Before
using forward_observation, the local operator must verify the current collector
schema and that its actual provider feed is genuine market observations (not
synthetic sandbox values), exact instrument, price basis and whether bar time
is start or end. The bridge does not infer these from the sandbox label.
The command requires an explicit verified feed identity, price basis and clock
convention. Do not supply invented values to bypass these requirements.
The source must commit SPY history captures in increasing canonical UTC receipt
order. A changed schema or source identity requires explicit reconciliation.

After local verification and synchronization with main, use the existing
Python environment, private paths, and verified values:

    python -B -m midas_core.market_learning_bridge --collector PATH --ledger PRIVATE_PATH --verified-feed VERIFIED_ID --price-basis VERIFIED_BASIS --bar-time start

Use end instead of start if the verified source labels completed bar ends.
Add --run for continuous foreground polling of local SQLite only. Do not start
the suspended trading runtime or schedule a duplicate collector. The Operations
Service must still integrate supervision, failure alerts, scheduling and
retention before unattended acceptance.

The source cursor advances only after durable handling; a restart can retry
already graded endpoints safely. A batch processes recorded history in actual
receipt order; old endpoints grade exact previously issued forecasts. Neither
delayed nor missing data is fabricated into a fresh forecast. A new forecast
requires a current regular-session completed reference less than one minute
old, contiguous observed pattern, and target within the session (including
early close). Initial exploratory candidates are pooled and one-move sequence,
5-session window, 15-minute horizon; configure other bounded candidates using
repeated --candidate lookback,window,horizon. These defaults are not selected
production rules. A gap results in warmup, not a guessed pattern. A delayed
outcome can update learning if its originating session is still retained.
No orders, model promotion, independent validation or profitability claim.

Only the known SPY history journal shape is implemented here. The current
uncommitted local collector, held instruments, FMP discovery and option bars,
extended sessions, common Parquet/DuckDB interface, historical bootstrap,
retention and correction reconciliation, Cronkite and Jimmy remain pending.
Regression tests use synthetic fixture captures; actual local integration
requires evidence from the installed collector, not a synthetic result.
