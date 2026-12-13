# Market-hours quote check

Run `python -B -m midas_core.paper_quote_probe --database <private-local-database>` during the regular equity session. This reads one SPY snapshot and requests a same-expiry near-the-money call and put together. Check market hours separately against the exchange session for that date. Prices are retained locally for up to six calendar months when the probe runs regularly. Include this private database in the established purge procedure if the probe is discontinued.

The result records the broker quote timestamp, request receipt time, two-sided price and explicit feed delay. A missing delay is unknown. A last-trade time cannot establish bid/ask freshness. A missing contract leaves a gap. These two sampled contracts provide diagnostic evidence only. They do not establish coverage of every strike, a fill, or permission to place an order.

Webull documents the [stock snapshot](https://developer.webull.com/apis/docs/reference/snapshot/) and [option snapshot](https://developer.webull.com/apis/docs/reference/option-snapshot/) separately.

## Supervised Monday check

On December 14, 2026, the project calendar opens at 08:30 Central and closes at 15:00 Central. After confirming the sandbox identity, run from the reviewed checkout in PowerShell with the project environment active.

```powershell
python -B -m midas_core.paper_quote_probe --require-core --database "$env:LOCALAPPDATA\Midas\paper-readiness\supervised-quotes.sqlite3"
```

Outside the session the command exits before client creation or journal access. Require exit code zero and `session_check_passed` true. All three quote timestamps and both receipt times must fall within the session. SPY must still be fresh when the options arrive. A premarket timestamp at the opening bell fails even if it is less than five seconds old. Record the observation time, delay and ages. Keep raw prices local. Leave placement disabled regardless of this diagnostic.
