# Midas lifecycle checkpoint — December 3, 2026

## December 3 local integration checkpoint (Codex, commit f13a1a0)
Verified on GitHub: `integration/paper-lifecycle` points to `f13a1a0d13e5e018381fea51308e4db5c33fcbe2`; PR #13 draft head `953ce181` and PR #14 draft head `d984987`. Their code is consolidated on integration branch, **not main**. Codex reported clean integration worktree and **172 passing local tests (85 core + 80 agent + 7 synthetic research)**; independently running the tests from ChatGPT is not possible. Original checkout retains `quick_wins.patch`; do not overwrite.

### Verified local observations as reported by Codex
- Webull sandbox reachable December 3 regular trading hours. At 12:23 p.m. Central, Individual Cash balance readable, **0 open positions**, **0 open orders**.
- Same-day SPY call and put option quotes **15 minutes delayed**; Barry requires zero feed delay and fresh quote no older than five seconds.
- November 18 client order: detail returned **HTTP 417 OPENAPI_PARAM_ERR**; no matching order in queried history. **Disposition unknown**, cannot assume not placed or automatically retry. Quarantine its claim.
- November 19 submission: detail and history agree **CANCELLED**, 0 filled.
- Read-only runtime against copy of submission journal: `blocked_reconciliation`, no new event processing.
- Joe monitor now reads same-account position snapshot once/poll and retains broker USD cost price. Nonempty-path only regression tested. No net valuation until closeable qty and all-in costs known.
- Existing five-minute scheduled task runs **from original checkout**, not the consolidated integration worktree. Deployment branch mismatch is a critical risk.

### Immediate owner / local development priorities
1. **Broker reconciliation lane:** seek authoritative November 18 client-order disposition via supported broker history/support, retaining unique account/client IDs privately and response timestamps. Do not resubmit. If the provider cannot resolve, keep quarantine and provide a safe procedure for a new, unrelated paper intent only after demonstrably eliminating duplicate/order-exposure risk.
2. **Quote entitlement lane:** verify whether sandbox offers zero-delay *SPY options* quote permission and whether the API returns genuinely current event timestamps. Distinguish SPY underlying data vs OPRA options; read-only tests only. Document entitlement/limitations and authorized low-cost alternatives if necessary; do not spend without owner approval.
3. **Execution/deployment lane (parallel):** consolidate with draft PR review and CI; align scheduled monitor/executor with intended integration checkout after safety review; test blocked/no-trade schedules, stale data, restart and reconciliation. Never activate broker placement until both safety gates are resolved. Do not merge blindly or replace original checkout and quick_wins.patch.
4. Keep WP2H reserved data and backups independent; Claude independent code review at planned milestone.

**Next operational acceptance:** documented order disposition + fresh quote entitlement + supervised end-to-end paper lifecycle; current December 14 target remains but actual sandbox access is gating. Every nontrading task should continue while broker obstacles are addressed. No live trades, no unverified profitability claims.
