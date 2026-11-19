# Open work at stopping point

- Finalize Warren's risk-approval routing for genuine closing orders; Felix's administrative role is settled.
- Define aggregate exposure/max-loss policy, profit-taking and loss exits, partial exits, and Jones update frequency.
- Verify broker/product expiry cutoffs and configure an earlier exit buffer; define unsellable-position handling.
- Webull is selected for market data and later paper/live execution. Jones's read-only adapter is in PR #4; an authenticated sandbox history pull still requires a sandbox App Key and App Secret. Live OpenAPI access later requires an active eligible Webull brokerage account.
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
