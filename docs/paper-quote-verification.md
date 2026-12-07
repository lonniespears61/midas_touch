# Market-hours quote check

Run `python -B -m midas_core.paper_quote_probe --database <private-local-database>` during the regular equity session. This reads one SPY snapshot and requests a same-expiry near-the-money call and put together. Check market hours separately against the exchange session for that date. Prices are retained locally for up to six calendar months when the probe runs regularly. Include this private database in the established purge procedure if the probe is discontinued.

The result records the broker quote timestamp, request receipt time, two-sided price and explicit feed delay. A missing delay is unknown. A last-trade time cannot establish bid/ask freshness. A missing contract leaves a gap. These two sampled contracts provide diagnostic evidence only. They do not establish coverage of every strike, a fill, or permission to place an order.

Webull documents the [stock snapshot](https://developer.webull.com/apis/docs/reference/snapshot/) and [option snapshot](https://developer.webull.com/apis/docs/reference/option-snapshot/) separately.
