> Historical engineering record, not a current assignment or status list. For current pending work use [OpenIssues.md](../OpenIssues.md) on main.

# Carnac, Joe and Ben paper replay — December 2, 2026

A local command now runs the existing Carnac forecast, Jones trend, Joe decisions and order intents, Warren risk check, Felix position/order validation, Barry simulated fills and Ben financial audit together. Ben validates the linked evaluation records and grades direction with Pi. The path uses deterministic Python and requires neither broker connectivity nor model inference.

From the repository root, run the following command with a new local output filename. The supplied JSON contains invented prices and headlines.

```powershell
.\.venv\Scripts\python.exe -m midas_core.paper_session tests/fixtures/paper_sessions.json "$env:TEMP\midas-demo-01.json"
```

## Frozen development candidate

`spy-news-jones-paper-v1` is an engineering baseline chosen before any reserved outcomes were read. One scheduled 10:00 Eastern decision per registered SPY trading session selects the most recently observed same-day Cronkite candidate, with observation ID as the tie breaker. This intentionally admits one candidate across the stream. Preserve individual story versions and source timestamps. Carnac uses rules version 2026-11-24.1. Enter only when its SPY up/down forecast matches Jones's one-minute trend over the five contiguous, available bar closes ending at 10:00. Abstain on missing evidence, insufficient bars, flat or conflicting signals.

Joe requests one standard same-day SPY call for up or put for down, strike nearest whole dollar (half rounds up). A missing eligible strike produces no entry. Use the observed ask for entry and bid for exit with at least one displayed contract on the executable side. Each simulated fill samples the latest available valid two-sided quote one second after the decision, with the existing five-second maximum quote age and zero feed delay. Exit decision time is 10:15 Eastern. Warren checks the opening exposure and fees; a close has to reduce an existing position, and Felix checks the exact contract and quantity. Each session uses the same stated paper starting equity. An unresolved exit suppresses period net, drawdown and target judgments. A later session in that case is a standalone trial. The runner does not model assignment or account carryover.

## Input and accounting

The fixture is the packet format. Supply a prespecified list of exchange trading dates within one month and one session for every date. The caller must verify session-calendar and source completeness, including the distinction between a quiet day and a feed outage. Bar timestamps label minute starts, and availability follows the minute end. Use timezone-aware event and receipt timestamps for raw source versions, quotes and bars. Historical quote snapshots need a defensible quote-event clock as well as the time the snapshot became available. Refreshing the event timestamp to the snapshot boundary would allow stale markets to pass. No archive importer or permission to open reserved outcomes is implied.

Enter the combined commission and exchange fee per contract per side, adverse round-trip dollar slippage per contract, actual trading days in the month and Ben's itemized monthly bills. Supply any incremental costs under the corresponding session in `daily_cost_records`. Preserve unknown billed amounts as pending. Ben charges the spread through observed fill sides, then fees and slippage once, and allocates operating costs to idle days too. The per-trade pricing record separates fees and slippage, and Ben's legacy deduction field totals them. Output includes decision and order lineage, prediction grades, unresolved exits, daily financials, mean net, sample standard deviation and peak-to-trough drawdown of daily net. Keep real packets and generated reports local.

## Verification and evidence limits

The normal CLI completed on two synthetic sessions. A $1.10 ask to $1.25 bid yielded $15 gross on one contract. After $1.30 in fees, $1 slippage and $1 daily operating cost, Ben reported $11.70. The idle session incurred $1, bringing the mean to **$5.35 per day**, daily sample standard deviation to $8.98 and drawdown to $1. A separate test produced a successful bearish forecast and a losing put. These are arithmetic and integration checks. Two invented sessions provide no estimate of repeatable profitability, fill probability or out-of-sample uncertainty.

In the checkout's existing virtual environment, `python -m unittest discover -s tests` passed all 44 tests. Separate discovery under Carnac, Joe, Ben, Warren, Felix, Barry and Jones passed 10, 2, 15, 4, 2, 9 and 17 tests respectively (103 total). Targeted cases cover both option rights, delayed inputs, bar gaps, invalid/stale/crossed quotes, unavailable exits, rejected entries, cost completeness and inclusion of idle days.

The read-only acquisition checkpoint showed 21 of 67 downloads marked complete during verification. Off-site reconciliation remains pending the [WP2H completion gate](wp2h-completion-gate.md). No acquisition command, reserved market-data read, purchase or broker order was part of this development run. Before a performance evaluation, register the chronology, quote-clock assumptions and cost packet, verify source coverage on exposed dates and retain session-level uncertainty. The $10 net-per-day objective remains open.

## December 3 paper-runner progress

Joe now emits position checks five and ten minutes after a simulated entry, followed by the existing fifteen-minute exit decision. Each check links to the opening fill and selects only a fresh contract bid with available size at that check's timestamp. Missing bids stay missing. Entry abstentions distinguish insufficient bars, forecast absence, disagreement and missing liquidity. Offline order intents carry their origin inside the order fingerprint. Barry rejects marked replay or synthetic orders before any sandbox preview, even with matching approvals.

The local replay command still produced one closed synthetic trade and $5.35 mean daily net over two sessions. Tests exercised a fresh five-minute mark, missing ten-minute mark, broker rejection and unchanged costs. These are offline checks. The persistent broker scheduler, actual sandbox reconciliation and deployment acceptance remain open under [issue 11](https://github.com/lonniespears61/midas_touch/issues/11). No broker or acquisition operation was invoked.


## December 11 — Warren risk integration and regression correction (PR #25)

Code and tests verified on `d8d3020eed0d3bba11f513bc05dc468fef2c1ec7` on `fix/warren-projected-daily-loss`. The approved loss floor is the smaller of the $10 daily target and 5% of current equity; projected entry risk includes committed exposure, new premium and supplied fees. The profit target is not a ceiling. Joe and Warren now consult the same durable anomaly ledger opened from the operational paper journal; entries are checked again before claiming and placement. Covered exits remain subject to the existing position/quantity, account and authorization controls, without an anomaly entry hold preventing closure. The previously approved independent sandbox-account mode check is retained; no live execution is enabled.

Synthetic premium fixtures were corrected to fit the unchanged risk limit, retaining explicit rejection coverage for over-budget premiums, invalid approvals, stale quotes, uncertain claims, restart recovery and duplicate protection. The runtime tests cover ledger persistence, unavailable state, a new hold before claim/placement, covered exits during a hold, factory journal/account wiring and a mode change before placement.

Verified GitHub Actions runs on the stated commit: push Logic hardening 48798539335; PR Logic hardening 48798548115; Evaluation and agent skeletons 48798548038; Ben 48798548002; Cronkite live 48798548157; Cronkite/Carnac 48798548004; Jones 48798548008. All seven completed successfully. System discovery: 154 tests, 153 passed and one skipped (official Webull SDK unavailable); Joe 2, Felix 2, Warren 5, Barry 20, Ben 15, Cronkite 26, Carnac 10, Jones 17 all passed. Duplicate executions of the same suites are not counted twice: 250 passed, 1 skipped across distinct suites.

Earlier failures: 48793317048 (10 system failures and 5 errors); 48798027568 (Barry 2 failures and 11 errors). Both corrected without relaxing risk. Code commits: a919aec (system fixtures), be39a3d (shared runtime suspension), bb766be (Barry fixtures and execution-mode reconciliation), d8d3020 (factory and late-mode regression).

This is offline/mock evidence only. Actual Webull SDK/account/quote acceptance, complete cost and exposure reconciliation, the authorized local owner-authentication transport, and supervised operational acceptance remain unverified. No order, live activation, market data purchase or new spending occurred. PR #25 remains draft pending operational acceptance and authorized integration; no main merge is claimed.
