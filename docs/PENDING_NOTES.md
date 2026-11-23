# Open work at stopping point

- Finalize Warren's risk-approval routing for genuine closing orders; Felix's administrative role is settled.
- Define aggregate exposure/max-loss policy, profit-taking and loss exits, partial exits, and Jones update frequency.
- Verify broker/product expiry cutoffs and configure an earlier exit buffer; define unsellable-position handling.
- Deferred November 23, 2026: verify the account's Webull OPRA Real-Time Non-Display OpenAPI entitlement and actual monthly cost. The sandbox is connected, but the tested SPY calls and puts reported a 15-minute delay. Webull says the sandbox inherits the corresponding API entitlement. [Webull market-data permissions](https://developer.webull.com/apis/docs/market-data-api/overview/)
- Independent data-only fallback to evaluate: ThetaData Options Value lists real-time option quote snapshots at $40/month before tax. Options Standard lists $80/month and supports streaming option quotes. Confirm personal automated-use terms and measure quote age before committing. Any alternative supplies data only, with Webull PaperTrade retaining order execution. [ThetaData pricing](https://thetadata.net/subscribe) · [Endpoint coverage by plan](https://thetadata.net/docs/Articles/Getting-Started/Subscriptions.html)
- Acceptance check for either source: during regular market hours, compare the exchange quote timestamp with Midas receipt time for the exact SPY call and put. Require a valid bid and ask, verified real-time feed access and quotes within the existing five-second freshness limit. Include any actual subscription in Ben's operating costs.
- Reconcile actual monthly bills, including the Midas share of subscriptions and Codex usage for development and operation. The $20.59 infrastructure and data estimate covers only part of the budget. See [financial baseline](FINANCIAL_PERFORMANCE_BASELINE.md).
- Keep current free Cronkite news sources unless a paid source is explicitly approved; implement the agreed three-minute minimum interval between Cronkite source checks.
- Implement report schemas from agreed Carnac fields, durable order identity/reservations, position synchronization, fill reconciliation and manual outcomes.
- Reconcile old Cronkite policy files and Warren prototype with current roles, including Felix validation and single-source alerts.
- Restore/inspect saved prototype ZIP separately; only code actually present in GitHub is included here. No unverified Barry code or tests claimed.
- Implement Ben's approved financial-performance measurements from docs/FINANCIAL_PERFORMANCE_BASELINE.md. The minimum paper-trade evaluation sample remains open.
- Define retention periods, replay method and Ops communication/exit behavior during failures.
- Confirm unknown name inspirations where desired; do not infer them as facts.
- Specify Sherlock investigative routing and any future portfolio authorization.
- Verify offline tests before any broker integration. No live trading authorization.
