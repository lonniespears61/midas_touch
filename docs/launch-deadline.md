# Midas launch deadline

Owner requirement (2026-12-02): operational autonomous paper trading before December 25, 2026. Internal management target: December 14, subject to actual implementation and broker readiness; not a guarantee.

Milestones: Dec 4 acquisition/backup and local coordination; Dec 8 Carnac/Warren/Joe integration; Dec 11 end-to-end tests, ledger and Ben evaluation; Dec 14 paper launch; Dec 15–23 monitoring and correction; Dec 24 readiness report. Acquisition and research run in parallel and must not unnecessarily block operational integration.

**Verified 2026-12-02 progress:** commit `c451cdd` implemented integrated offline Carnac/Jones/Joe/Warren/Felix/Barry/Ben deterministic paper replay; local report records 103 passing tests and two synthetic sessions. The $5.35/day synthetic mean validates arithmetic only. The system has NOT demonstrated unattended scheduling, actual broker paper fills, persistent position management or repeatable profitability. Existing `midas_core.webull_paper`, `midas_core.paper_monitor`, `midas_core.orchestrator`, and `agents/06-barry/webull_paper_orders.py` provide components to integrate rather than rewrite.

**Critical path:** persistent scheduling and recovery, verified timely market input, Joe risk-gated Webull sandbox order submission/ack/position reconciliation, complete daily Ben audit, operational failure testing. Webull market data has been observed delayed; block paper order routing when freshness cannot be established. Simulation and broker paper executions must remain distinct. Do not trade real money.

Acceptance: autonomous monitoring, timestamped predictions or abstentions, paper-only risk-approved execution, position management, transaction records, daily net P&L and expenses, bounded recovery, stale-data and duplicate-order protection. No forced trades. No live money without explicit owner approval. Existing $10/day net objective and cost limits remain unchanged.

Report milestone evidence and schedule risk; escalate genuine owner-only blockers promptly. Continue independent work without routine approval. Local execution requires an active local session; do not claim unattended work unless actually running.
