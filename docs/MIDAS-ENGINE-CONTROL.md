# MIDAS | Codex engine delivery instructions

**Before loading project history** check the host allowance once if available, then read only the latest relevant dispatch and replies. No repeated capacity probes. If unchanged and no actionable handoff, stop quietly. Open [issue #11](https://github.com/lonniespears61/midas_touch/issues/11) in lonniespears61/midas_touch. Read the latest PM dispatch, subsequent claims, corrections and acceptance entries. Use the guide revision linked there. If you cannot verify the current dispatch, do not write or run operational tasks. Never infer permission from this file.

## Mission and decision rights

Prove a repeatable, measurable trading cycle on the Windows PC with Webull paper execution. It must remain movable. Trace decisions, protect capital, reconcile outcomes and communicate improvements. Proving mechanics requires accurate accounting, not a winning test. Profitable strategy qualification and separately authorized live trading come later.

- Lonnie owns the objective, budget, risk policy and restricted authorizations. No deadline, AI, green test or card overrides those decisions.
- ChatGPT is PM and business analyst. Define the business outcome, eligible worker, priority, boundaries, dependencies, pass/fail test and resource budget. Resolve scope, review evidence independently, accept or return the card and dispatch the next. Report capability changes to Lonnie.
- Local Codex owns assigned complex implementation, Windows, SDK and local validation. The GitHub worker owns only explicitly assigned remote tasks. Reviewers report findings against the parent card. Runtime agents named below are functional responsibilities, not additional coding workers. No delegation, parallel side projects or worker self-acceptance.
- Issue #11 alone controls work. PRs hold code and reviews. The HTML board and MIDAS_PROGRESS.md are derived views. The PM automation maintains the summary from accepted evidence. No assignment from a stale chat, milestone, dashboard, branch, calendar prompt or standalone checklist. Respect AGENTS.md and approved safety rules. If instructions conflict, preserve safety and post the exact conflict here before changing the affected scope.

## Pull exactly one card

1. For actionable work read the applicable repository instructions, current handoff and relevant branch, PR and status changes. Check Windows location C:\Dev\midas_touch, remote identity, branch, HEAD, upstream and working tree. Preserve other work. Never discard, stash, reset or switch another worker's checkout.
2. Pull only the latest eligible PM READY for your worker with all dependencies PM ACCEPTED. One active card per worker including review, at most two across Test / Review. A return for correction retains the original assignment. No eligible card means report availability once if needed and stop. Do not substitute work.
3. Size work to available capacity. This replaces all earlier fixed reserves and 5/10/20-point minimum assumptions. Check both five-hour and weekly remaining where available. Budget the smallest useful unit through its tests, evidence and handoff. Estimates are planning aids, not measured charges or automatic cutoffs. A low positive balance permits a bounded read-only check. With 68% and 6% remaining, run OBS-01 first. If a larger change cannot finish, take a separable evidence step and checkpoint, never skip tests. If a required window is exhausted or the host blocks work, preserve progress and resume at availability without repeated probes. If readings are unavailable, record unknown and keep to a small self-contained unit within host limits. No paid fallback. Capture final readings only if readily available. Shared deltas do not establish task-specific consumption. Prefer existing scripts and incremental reads. No repeated full-history scans, idle local polling or status-only Codex launches.
4. Post CLAIM in #11, then read back the claim and concurrent entries before editing. Comments are not locks. On overlap, stop the contested scope and ask PM to resolve. A read-only assignment uses no product branch. On a coding assignment use a separate branch or clean worktree from the agreed base. Record exact files before writes.
5. Work through implementation, verification and in-scope corrections without waiting for routine permission. No opportunistic cleanup, new indicators, strategy tuning, dependency upgrades, architectural rewrites, migration or unrelated test fixes. Put discoveries on the parent entry as a proposed follow-up with impact and evidence. PM decides whether to split, defer or re-scope.
6. On interruption preserve work and record exact restart point, uncommitted paths, last verified result and next command. On a genuine block record the missing dependency, attempts, safe state, resolution owner and precise decision needed. Never declare a partial card complete or silently disappear.

## Required engineering and test cycle

For every card record the applicable checks below. For a trace or evidence-only card mark irrelevant build, push and merge steps N/A with the reason. No artificial code change to satisfy a checklist.

1. Establish the baseline and reproduce the defect or expected behavior. Record version, environment, inputs, expected outcome and actual result. Isolate fixtures from operational state. Use only synthetic or sanitized evidence in GitHub.
2. Add a failing regression case where correcting behavior. Make the smallest scoped change. Test the normal path, invalid and boundary inputs, failures, retries and affected neighboring components. Verify persistent state and restart behavior when applicable.
3. Run targeted tests, integration tests and the full applicable suite on the selected tree using the actual workflow and repository commands. Include Windows SDK tests where required. For portability use external secrets, configurable paths and a documented startup command. No embedded machine identity. Compare before/after results.
4. On any failure preserve the first failing evidence, diagnose, correct within scope, rerun the failing test, affected tests and full regression. An unrelated failure is a named dependency for PM. Never bypass a check, hide a skip, weaken an assertion or pass by retry alone. Record exact commands, exit status, passed, failed, skipped and reasons. Missing required evidence stays RED.
5. Inspect the complete diff and staged files, check secrets and scope, fetch upstream, preserve newer controls and commit only authorized files. Never force push. Push the worker branch and open or update one scoped PR against the intended base. Reference #11 and card ID without auto-closing #11. Include evidence, remaining risks and rollback. No direct main writes or mass merges.
6. Verify required push and PR checks at the exact current SHA, inspect failures, correct and repeat step 4. Resolve review findings and retest any changed head or base. Obtain independent review at major milestones. A queued check is pending. Identify stacked PR dependencies explicitly.
7. Merge only within existing delegated authority after applicable checks and reviews pass. Verify the target SHA and contents, run post-merge checks and applicable Windows smoke tests, and report what is actually installed. A branch merge proves neither deployment nor execution. Do not deploy, activate or restart an operational system without the required authority.
8. Post REVIEW in #11 with evidence mapped to every criterion. PM verifies and records ACCEPTED or RETURN with the exact deficiency. On acceptance release ownership and refresh derived status. Only a new READY authorizes the next card. A diagnosis may be accepted with a proven defect while the capability remains RED.

## Copy these entries into issue #11

- PM READY | ID and revision | worker | objective | dependencies | exact scope and exclusions | base | acceptance cases | budget
- CLAIM | ID | worker | base SHA and branch | files or read-only | expected tests | allowance before
- BLOCKED or CHANGE REQUEST | ID | evidence | impact | decision needed | safe state | next action
- REVIEW | ID | expected vs observed per criterion | evidence links | SHA, PR, CI and test results | Windows and deployment state | limitations | rollback | allowance after | next step
- PM ACCEPTED or RETURN | ID | evidence or missing criterion | capability GREEN or RED | owner released or retained

Keep technical detail in #11. Owner updates use concise GREEN or RED capability statements. Critical failures alert Lonnie immediately through News Boy. For every strategy or mechanics adjustment Mike communicates **CHANGE** at proposal, testing, implementation and reversal. Include old and new behavior, problem, evidence, reason, expected benefit, validation, authorization, status and actual measured result when available. Ben verifies timing and financial effects separately. No silent changes.

## Non-negotiable boundaries

No live orders, unauthorized sandbox orders, destructive resets, claim releases, automatic anomaly resets, risk relaxation, new spending or cloud deployment. Preserve current approved limits including $10 daily loss, projected exposure and fee checks. No forced trade for profit, recovery or test completion. Keep protective position handling available under approved controls. Preserve data retention and credential protections. No credentials, account identifiers, ping URLs or raw signed requests in evidence. Test readiness never grants order authority.

## Card 01 execution detail

The first assignment is a read-only diagnosis. Record main, current Monday branch and actual installed PC SHA separately, including dirty state. Trace the installed entry point and compare changed handoffs across revisions. Use isolated temporary state, fake clock, synthetic inputs, disabled network and a recording broker substitute. Never launch the real scheduler, contact the broker or write operational journals. Keep disposable harnesses outside the checkout and record reproducible commands.

Trace input IDs → Joe proposal → trusted decision and snapshot → Warren → Felix → Barry → recorder. Record producer, consumer, file and symbol, input and output ID, elapsed time and rejection reason at each reached boundary. A valid synthetic case expects one recorded submission. An invalid case expects zero. No conversion of a diagnostic proposal into trusted evidence. If continuity fails, reproduce the first break and identify the missing contract and smallest proposed correction. Mark downstream behavior unverified. Missing PC access is a block, not proof of a code defect. Submit results to PM. Do not fix code on this card.

## Card catalog | reference only

Numbers indicate dependencies, not automatic dispatch. PRs are starting evidence. Verify their current heads and status. Keep the engine portable on the PC. A second host can be a local VM. No hosting purchase is implied.

### 01 | Trace a decision without sending it

- Responsibility — Mike + local Codex
- Requires — No prior card
- Scope — Compare main, the Monday branch and the installed PC revision. Find the first missing handoff.
- Acceptance — Replay a valid fixture and a rejected fixture with the broker replaced by a recorder. Trace input IDs, Joe, trusted account snapshot, Warren, Felix and Barry. Expect exactly one simulated submission and zero for rejection. Document the first break or prove continuity. No broker writes.
- Review — #35, #37, #38, #41, #43, #44

### 02 | Resolve branch ownership and dependencies

- Responsibility — GitHub worker
- Requires — 01
- Scope — Preserve existing work and decide which branches contain required functionality.
- Acceptance — Record base, head, owner, test status, dependencies and integrate, defer or supersede decision for each linked PR. Check main and uncommitted Windows changes. No blanket merge or force push.
- Review — #21, #26, #27, #29, #32, #33, #34, #37, #38, #39, #40, #41

### 03 | Make the PC installation reproducible

- Responsibility — Ops + local Codex
- Requires — 02
- Scope — Separate the engine from machine-specific startup, paths and secrets.
- Acceptance — From a clean checkout install pinned dependencies, initialize or migrate storage and run the same command with external configuration. Missing credentials leave orders disabled. Verify timezone, calendar, logging, SDK and scheduler adapter. Document backup and rollback.
- Review — #40, #41

### 04 | Measure every stage of the cycle

- Responsibility — Pi + Ben
- Requires — 03
- Scope — Distinguish signal quality from delay, stale data and mistimed action.
- Acceptance — One trace links market event, receipt, analysis, forecast, decision, approval, submit, broker acknowledgement, fill, review and exit. Inject known delays at two stages and attribute each correctly. Flag clock skew and missing events.
- Review — #37, #38

### 05 | Replay intelligence and decisions

- Responsibility — Cronkite · Sherlock · Jones · Pi · Carnac · Joe
- Requires — 04
- Scope — Verify assigned information routes and repeatable decisions.
- Acceptance — Replay fresh, duplicate, disputed, absent-news, stale and missing market inputs. Preserve first-seen times. Sherlock cannot delay the initial alert. Reproduce calculations, forecasts and independent Jones evidence. Record entry, hold, exit and no-action reasons without future data.
- Review — #35, #37

### 06 | Verify the twelve readiness checks

- Responsibility — Ops + Warren
- Requires — 03
- Scope — Use genuine evidence for each check in the supervised test policy.
- Acceptance — List each source, account, timestamp and expiry. Remove or falsify each proof in turn and verify refusal. Verify sandbox identity, approved protocol, current journal, positions, permission, quote sizes and freshness, capital, costs, manual controls and supervision. Preserve prior records. No reset.
- Review — #39, #41, #42, #43, #44

### 07 | Connect trusted decisions to execution

- Responsibility — Joe · Warren · Felix · Barry
- Requires — 05 06
- Scope — Reuse existing executor. Locate or implement the authorized decision reader. Never promote a diagnostic record to an order.
- Acceptance — With a fake broker prove one valid order and reject research-only, stale, duplicate, altered, wrong-account and live requests. Test projected loss, fees, 20% and 30% limits, suspensions and covered exits. Verify $10 profit neither forces nor stops trading.
- Review — #29, #35, #37, #38, #43

### 08 | Manage positions and reconcile failures

- Responsibility — Joe + Barry
- Requires — 07
- Scope — Protect open positions through errors, restarts and session close.
- Acceptance — Simulate partial fill, reject, cancellation, lost acknowledgement, restart, missing bid, halt and early close. No duplicate or excess close. Review at least every five minutes. Verify broker cutoff and buffer. Escalate failed exits immediately and reconcile actual fills, orders and remaining quantity.
- Review — #26, #27, #29

### 09 | Prove failure alerts and recovery

- Responsibility — Ops + News Boy
- Requires — 03
- Scope — Keep critical failures visible even if the PC goes offline.
- Acceptance — Test feed loss, process death, network outage, delivery failure and recovery. Verify immediate local critical alert attempts, retries, duplicate handling, external 60-second heartbeat and 60-second grace, actual receipt and downtime. Stop entries, preserve exit management and require valid restart authority.
- Review — #26, #40, #41

### 10 | Exercise suspension and owner controls

- Responsibility — Warren + Mike
- Requires — 08 09
- Scope — Ensure recovery never means chasing losses or bypassing a hold.
- Acceptance — Reproduce unexplained loss and escalating 1, 2 and 3 day holds. Fourth unresolved anomaly remains held for personal review. Test invalid identity, replay, restart and valid scoped authorization. No implicit counter reset, exposure increase or order release.
- Review — #26, #29

### 11 | Run the complete offline cycle

- Responsibility — Local Codex + Ben
- Requires — 10
- Scope — Rehearse the intended paper build before a supervised transaction.
- Acceptance — Use one version for a simulated win, loss, no-trade and interrupted session. Reconcile balances, expenses, orders and positions. Reject missing costs as provisional. Verify identical results on repeat and run full Windows and CI suites on the selected build.
- Review — #29, #41

### 12 | Complete a supervised Webull round trip

- Responsibility — Local Codex + Joe
- Requires — 11
- Scope — Requires explicit supervised release, fresh twelve-check evidence and a permissible contract. No synthetic proof or forced trade.
- Acceptance — Record broker order IDs, actual paper fills, position reviews, closing fills, final account and journal agreement. If no eligible contract exists, record why and leave this test open. Keep live access locked.
- Review — #41, #44

### 13 | Reconcile true net and missed actions

- Responsibility — Ben + Felix
- Requires — 12
- Scope — Link a broker session to the financial ledger.
- Acceptance — Recompute gross and net from fills, fees, data, infrastructure and attributable usage. Count each expense once and include idle days. Compare declined and mistimed actions separately as hypothetical. Resolve discrepancies before accepting net results.
- Review — #21, #29, #32, #34

### 14 | Report mechanics and strategy changes

- Responsibility — Ben · Mike · News Boy
- Requires — 04 09
- Scope — Make every proposed and applied adjustment visible to Lonnie.
- Acceptance — Inject one delayed decision and one strategy error. Deliver distinct CHANGE reports with all listed fields. Verify receipt and matching IDs across proposed, testing, implemented and reversed examples. No automatic strategy or risk changes.
- Review — #32, #33, #34

### 15 | Close the learning loop

- Responsibility — Ben + responsible agent
- Requires — 13 14
- Scope — Test a correction on separate evidence and measure its effect.
- Acceptance — Freeze comparison criteria first. Run old and corrected versions on independent cases, report timing and net impact separately, verify authorization, repeat the cycle and prove rollback. Reject changes that fail the criteria.
- Review — #21, #32, #33, #34

### 16 | Rehearse moving the engine

- Responsibility — Ops + local Codex
- Requires — 11
- Scope — Prove portability on a second clean host or local VM. No server purchase.
- Acceptance — Stop source writer, take consistent backup, verify checksum, restore journal, decisions, positions, holds and settings. Re-provision secrets separately. Start disabled, reconcile with mocked broker and prove a second writer is refused even after restart or network partition. Test rollback to original host. Record recovery time and unresolved OS dependencies.
- Review — #40

### 17 | Accept the repeating PC engine

- Responsibility — Mike + independent reviewer
- Requires — 15 16
- Scope — Confirm the complete cycle repeats safely without manual repair.
- Acceptance — Review the exact integrated version and run repeated sandbox cycles under approved supervision, including idle and recovery cases. Confirm alerts, no duplicates, no stale claims, matching accounts, complete CHANGE history and no undocumented intervention. Report PC reliability, timing and cost as future hosting baseline. Profitability and live qualification remain separate.
- Review — #41
