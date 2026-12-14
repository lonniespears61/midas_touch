# December 14 Windows launch handoff

The PC observer runs independently of placement. It cannot arm the supervisor, create approvals, migrate the operational journal or submit a trade. Forward observations record abstentions. Joe's separate proposal record can express enter, hold or exit after verifying the corresponding evidence. A qualifying approved decision must come through a separately configured trusted runtime. Never promote a replay result or an observer record to an order.

### Healthchecks runtime monitoring, December 13

The independent watchdog release `ef7b7da` runs alongside the unchanged `6915505` observer. Read-only Windows validation covered the continuous sandbox monitor, scheduler status, preflight, news, observation, linked decision records, closing positions and daily delivery. Sunday tests verified two consecutive scheduled heartbeats. The owner confirmed Telegram DOWN and UP for process-local connection loss and a separate simulated runtime crash. See [test times and remaining evidence](current-handoff.md) and [operator instructions](observer-watchdog.md). Neither drill established market-session readiness or trading authority.

The project virtual environment passed 291 tests under `python -B -m unittest discover -s tests` and 102 tests using the same command for each agent test directory. The installed research Python passed 13 tests with `python -B -m unittest discover -s research`. The final targeted run `python -B -m unittest discover -s tests -p "test*watchdog.py"` passed all 18 cases.

### Sunday integration of Ben, Joe, Warren and Newsboy

The draft branch incorporates PRs #31–38 through `26e8587`, `d4eb010` and `3a13b72`. Ben grades forecasts, reviews verified trades, audits Joe decisions, finds recurring outcomes across distinct sessions and suggests research questions. Newsboy composes the sixth output from those records. A missing alternative leaves opportunity unknown. No learning output changes a rule. Daily reports are frozen for delivery and split into individually tracked Telegram messages when needed.

The observer stores the completed-bar strike and held same-day contract quotes with explicit displayed sizes. Joe's research window is the 10:00 Eastern minute and the fixed exit review starts at 10:15 Eastern. Position and quote evidence must be fresh. The private optional review-cost-YYYY-MM-DD.json requires session, verified_at with timezone, verified set to true, source and a nonnegative round_trip_usd estimate. This is a documented research input, never a settlement or trading authorization. No verified December 14 estimate was available during deployment.

The interactive supervisor can supply independently verified holdings and Warren readers through the trusted_review argument. The scheduled observer has no such authority and cannot infer a position from a proposed entry. Unverified holdings require manual review. The joe_baseline_proposal, joe_warren_review, decision_review and daily records remain distinct from submitted orders. The dual-session rehearsal uses injected position and Warren evidence, including a missing exit bid. A third session tests abstention without late entry when the entry quotes are absent.

The integration includes Ben's forward grading and trade review through PR #30 revision `9fa6abd`. The following are Windows Central times. Run the PC signed in and awake. Install from a pinned local release with `tools/install_midas_observer.ps1`. The limited interactive tasks call `pythonw -B -m midas_core.launch_pc` from the release directory and use the paired Windows account. A session calendar filters days and early closes. The older five-minute monitor remains separate.

| Task suffix | Central schedule | Function |
| --- | --- | --- |
| preopen | 07:30 | Verify configuration, journal account, positions and open orders. |
| news | 08:00 then every five minutes until close | Cronkite polls due sources. |
| observe | 08:30 then every three minutes through close plus a final check | Read holdings, open orders and quotes. Record Jones, Carnac, Joe and Ben results. Flag position gaps above five minutes. |
| daily | 17:00 | Send the paired owner a Newsboy summary for each exchange session, including abstention days. |

Local files under `%LOCALAPPDATA%\Midas\Launch` remain private. The `launch` table in `launch.sqlite3` stores timestamped observations, quote evidence, prediction and decision IDs, position reads, errors, Ben diagnostics, accounting snapshots and daily reports. It prunes rows after six calendar months. The SPY midpoint diagnostic uses quotes received by issuance and by the 15-minute boundary. Missing or late evidence stays pending. The diagnostic does not grade the full Carnac horizon. Newsboy stores a send claim before contacting Telegram. Review sending or unconfirmed rows manually before any resend. No report can approve an order or change a rule.

The settlement reader expects independently reconciled local `settlement-YYYY-MM-DD.json` containing the session date, settlement and operating inputs described in [the acceptance record](priority5-acceptance-2026-12-12.md). It verifies the corresponding paper journal through fill_inventory and Ben. Missing charges, unfinished claims and missing legacy evidence withhold totals. Trades are flat-to-flat episodes by contract. Daily net includes overhead. The November 18 hold remains in force.

For an independently provisioned, supervised session, `launch_execution.supervised_cycle` handles only a first-attempt approved_paper event named `approved/<decision_id>` carrying that single decision ID. Existing runtime approval, quote, risk, ownership and validation checks remain mandatory. The queue records acknowledgement separately from confirmed fills and checks holdings after execution. Partial, failed or uncertain execution requires review. Do not configure placement until the broker history, approved strategy and trusted decision, authorization, monitor, settlement and capital readers are verified.

### Validation

Run from the release candidate checkout in the Windows project environment.

```powershell
python -B -m unittest discover -s tests -p "test_launch*.py"
python -B -m unittest discover -s tests -p "test_joe_*.py"
python -B -m unittest discover -s tests -p "test_newsboy_ben_report.py"
python -B -m unittest discover -s tests -p "test_ben_*.py"
python -B -m unittest discover -s tests -p "test_paper_accounting_chain.py"
python -B -m midas_core.launch_pc check
Get-ScheduledTask -TaskName 'Midas Forward *' | Get-ScheduledTaskInfo
```

December 13 preflight matched the original journal account read-only. Five Cronkite sources returned success. The mock broker exercised a supervised entry and exit with position readback. An in-memory day used 130 fictional observations, 125 assessed predictions and five pending. A separate synthetic trade sample exercised wins, losses and costs. Telegram confirmed one labeled private test delivery. These tests establish no forward performance or broker placement. See issue #11 for exact commit, deployment and regression evidence.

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

## December 11 follow-up — Windows and sandbox verification for issue #11

PR #25 subsequently merged at `ac6903ef44b6bd808bb22f33d180e44dce416c40`. Push workflow 48814997503 passed. The local Windows run on that revision reported 17 system errors, including SQLite handles held during temporary directory cleanup. The integration branch `fix/warren-windows-runtime` combines that main revision and alert branch `1265dfd` at `91ba3d2`. Commit `b14000f` explicitly closes Warren connections after transactions, persists a supervisor stop before network delivery and queues sanitized failures during stopped observations. A restart retries an unacknowledged alert with its original ID. Delivery remains at least once if the provider accepts a message but the response is lost.

Local verification on the code in `b14000f` used `python -B -m unittest discover -s <directory>` separately for each suite. The existing Webull environment passed 162 system tests including the official SDK sandbox routing test, plus Warren 5, Joe 2, Felix 2, Barry 20, Ben 15, Cronkite 26, Carnac 10 and Jones 17. The separate research suite required NumPy, unavailable in that environment. All 10 synthetic tests passed in the existing research environment. Total 269 distinct tests passed with no skips. No reserved outcomes were read.

Read-only checks after market close verified the individual cash sandbox account through the production paper factory, positive USD equity, zero positions and zero open orders. The original journal was opened read-only. One exact client detail returned CANCELLED with zero fills. The other returned HTTP 417 OPENAPI_PARAM_ERR. The date-filtered history request also returned 417, and default history matched neither claim. The November 18 claim remains quarantined. A cycle with an isolated journal copy and no dispatch handlers returned `blocked_reconciliation`, processed nothing and queued one alert. No order, cancellation, account change, activation or purchase was made.

Telegram transport and retry tests used simulated responses. Windows user configuration and confirmed private-chat delivery remained pending at this checkpoint. Keep credentials and broker identifiers private. The next broker step requires authoritative November 18 disposition. Still required are in-session fresh quote evidence, authenticated owner approval, verified cost and holding coverage, and supervised lifecycle acceptance. December 14 remains conditional.

### December 11 local Telegram and archive verification

The owner confirmed one private test message sent from this PC through a standalone Telegram API check. This verifies the paired destination. No live supervisor dispatch, incoming ACK, or scheduled reporting has been accepted. No additional messages were sent during regression.

The paper supervisor now requires an explicit process setting of `MIDAS_TELEGRAM_ALERTS_ENABLED=1` to select the configured Telegram sender. Credentials alone leave automatic sending off. The standalone sender requires an explicit `--send-test` and separate authorization. Existing undelivered episodes may retry when enabled. An ambiguous delivery can produce a duplicate with the same alert ID.

Reply directly to a failure alert with `ACK` in the paired private chat. The one-shot command `python -B -m midas_core.telegram_alerts --receipts EVENT_DB` checks pending Telegram updates against the existing event database. It sends nothing and does not advance the update offset. Exit 2 indicates a full page and potentially incomplete coverage. Another consumer or expired updates can also hide replies. No listener was installed. Receipts record local receipt time only once per delivered alert. An ACK never resolves the failure, changes supervision, authorizes an order or proves owner approval for any other action.

Windows offline verification passed 166 system, 97 agent and 10 synthetic research tests with no skips using the discovery commands and environments above. Mocked tests cover private sender and original bot checks, mismatched alerts, duplicate ACKs, restarts, disabled default dispatch, error handling and continued stop state.

Archive preparation matched 67 compressed OPRA deliveries to vendor sizes and SHA-256 values. Market-wide minute manifests cover the same 67 dates. Local copies agree on declared hashes and sizes. Private candidate input manifest for Ben revision 5e890c94 uses sorted compact JSON SHA-256 for each pair of compressed file hashes and the benchmark file map. Candidate digest `54539cc4b391acd9c1c62a2ee40a5c4e22cefdc2ed5390f0a063241741781133`. No outcomes decoded. Independent registration, spot coverage, cost assumptions and replay remain open. The November 18 quarantine remains in force.

### December 11 Windows verification of PR #27

At `6c3e833` the offline SDK contract failed on both installed 3.0.4 and isolated candidate 3.1.2. The legacy `get_order_history` rejected `start_time` before issuing a history request. Both SDKs provide `list_order_history`. Barry now requires that method and rejects an absent or incompatible interface without falling back. The wire test also checks the v3 version header because the legacy endpoint shares the same path.

The two SDK tests passed without skips on each version under the workflow socket guard. The Windows suite passed 167 system, 102 agent and 10 synthetic research tests using the earlier discovery commands. The PC remains on 3.0.4. No broker call, order, journal update or claim release occurred. Offline success does not explain every prior HTTP 417. The next supervised check is an authorized read-only sandbox history lookup covering November 18 Eastern time. An absent record cannot clear the claim.

Each of the 67 raw market-wide files matched the corresponding SHA-256 in the private paired manifest. The registration function at Ben commit `5e890c94` reproduced the candidate digest recorded above. This is local reproducibility evidence only. Independent registration, usable SPY coverage and cost validation remain outstanding. No outcomes were decoded.
