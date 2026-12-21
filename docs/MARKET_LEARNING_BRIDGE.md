# Market Data Service to Pi/Ben — read-only equity bridge

This increment consumes the known SQLite captures journal from
research/webull_evidence.py (authorized US_ETF/US_STOCK history rows) without another provider
connection or any modifications to collector files. It verifies completed
session-eligible OHLCV and uses the original provider bar timestamp plus actual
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
requires a current session-eligible completed reference less than one minute
old, contiguous observed pattern, and target within the session (including
early close). Initial exploratory candidates are pooled and one-move sequence,
5-session window, 15-minute horizon; configure other bounded candidates using
repeated --candidate lookback,window,horizon. These defaults are not selected
production rules. A gap results in warmup, not a guessed pattern. A delayed
outcome can update learning if its originating session is still retained.
No orders, model promotion, independent validation or profitability claim.

The known captures history journal shape is implemented here for verified
in-scope equity identities. Actual held/FMP symbol discovery and history
availability, option bars, common Parquet/DuckDB interface, historical bootstrap,
retention and correction reconciliation, Cronkite and Jimmy remain pending.
Regression tests use synthetic fixture captures; actual local integration
requires evidence from the installed collector, not a synthetic result.


## Verified extended sessions and approved equity inventory

The default command still reads SPY regular-session history. Supply
`--market-config PRIVATE_CONFIG.json` for a verified local inventory of SPY,
collector-qualified FMP candidates and actual holdings. The JSON shape is
`{"markets":[{"category":"US_ETF","instrument":"SPY","session_policy":{...}}]}`.
Each session_policy can contain premarket_open and afterhours_close (minute
aligned Eastern wall clocks), premarket_codes and afterhours_codes (actual
provider labels; include null only when verified timestamp-only classification
is appropriate). Use special_dates keyed by exchange date for explicitly
verified nonstandard-day policies. No extended session is assumed when these
are missing. The RTH session comes from the existing XNYS table. Dates with
special regular hours require an explicit extended schedule, rather than
assuming normal-day hours. Configured values must come from actual authorized
provider/instrument coverage; no fabricated session data or extra subscriptions.

The one process reads the same collector read-only and uses one evidence
ledger, independent per-instrument receipt cursors and session-separated
learning keys. The initial SPY cursor is migrated from the legacy table;
do not run the old and upgraded bridges simultaneously. The inventory may
add verified symbols on later polls. Retain admitted symbols in the durable
collector inventory across restarts, including temporarily disqualified
candidates with unresolved targets; the runner retains admitted streams
in memory during a run. This file is an integration contract for the local
collector, not a scanner implementation or evidence that it supplies history
for these symbols. Conflicting source identity or recorded schedule requires
reconciliation. Restart only the observation learner when necessary; never
restart suspended trading.

No patterns cross incompatible session boundaries. Late valid data still grade
the exact original target and remain learnable within the retained window.
Ben's review includes session-separated coverage and comparisons; end of
recorded sessions is not proof that all intended extended-hour coverage exists.
Actual provider labels, schedules, inventory, deployment, supervision,
retention/correction handling and operational validation remain local acceptance
requirements. Regression fixtures are synthetic. No trade eligibility changed.
