# Midas development efficiency rules

## Governing objective — profit from data-driven predictions and learning

**Owner direction December 27, 2026: Generate profit through predictions derived from our actual data, continuously improving those predictions by learning from outcomes.**

This objective governs every worker, assignment, research effort, code change, handoff and acceptance decision. Decide → Trade → Learn is the business process; collection, infrastructure, testing and reporting are supporting means, not independent objectives.

Before starting any task, establish (1) how it directly improves evidence-based predictions, executes trading decisions, learns from outcomes, or provides mandatory safety protection; (2) what measurable result advances net profitability or establishes an essential prerequisite; and (3) why it is necessary now. If the task cannot meet this test, defer it and prioritize a qualifying assignment. Do not invent a new approval checkpoint: apply this test within existing authorized scope.

Use already collected data and recover prior analytical findings before adding infrastructure, purchasing data or choosing strategies. Derive initial trading hypotheses from actual evidence, not available code, synthetic examples or conventional wisdom. Select the best supported minimally learnable rule, execute only after existing paper release and safety requirements are met, compare actual outcomes including abstentions and losses, and improve the next decision. Do not require perfection before an authorized paper experiment or mistake a passing regression, larger dataset, active service, or forecast accuracy alone for demonstrated net profit.

**Owner emphasis: learn to act.** Profit requires trading action, not indefinite observation. Use the best available data-derived hypothesis to reach an authorized paper-trading experiment as soon as the necessary evidence and existing safety/release gates permit. Learn from actual executed buy/sell outcomes; evaluate abstentions and missed opportunities against subsequent eligible evidence without treating hypothetical returns as realized profit. Do not demand perfect forecasts or proven sustained profitability before paper learning, force trades, or relax safety controls. If action is blocked, identify and address the smallest genuine blocker rather than extending analysis indefinitely.

**Owner direction: manage risk, do not seek to eliminate it.** Ordinary uncertainty and the possibility of an experimental paper loss are not, by themselves, reasons to reject every opportunity or delay authorized paper learning. Warren applies the approved risk limits and mandatory safety gates, not invented additional prohibitions. Within those limits, prefer the best evidence-supported actionable experiment; measure rejected and missed opportunities as well as executed outcomes. Do not force trades or bypass any existing approval, data, risk, or execution control. Preserve the current suspension until authorized release; no risk-limit changes or order authority are granted.

**Owner direction: learn the correct permissible risk.** Ben must learn the relationship between risk taken and net reward from actual data and authorized paper outcomes for each trade type, including position size, loss exposure, realized losses, drawdown, and missed opportunities from abstention. Compare evidence-supported risk choices within currently authorized limits; model counterfactuals separately from actual fills. Seek sustainable net profitability, not maximum risk, maximum trade count, or zero losses. Propose evidence-backed risk-policy adjustments when warranted, including tighter or less restrictive thresholds, with uncertainty and downside explicit. Warren continues enforcing the existing approved limits; changes to those limits require existing owner authorization and validation. Individual held-stock maximum loss remains undetermined. No new spending, orders, release or policy threshold is authorized by this learning requirement.

**Owner direction: continuous pattern discovery supplies trading hypotheses.** Pi must discover candidate patterns from actual existing data, not merely match a preselected rule. Search overlapping sequences of multiple lengths at each eligible observation, including alternating directions, and examine supported elapsed-time lags, periodicity, session/day/week effects, magnitude, volume, news and combinations when available. Patterns may manifest at any supported time or interval; do not assume arbitrary calendar boundaries, but preserve gaps, actual availability, instrument identity and session/holding constraints. Use bounded, progressively expanded searches driven by available evidence and computational cost, account for overlapping samples, multiple comparisons and chronological validation, and distinguish exploratory findings from proven performance. Deliver the first useful data-supported entry/hold/exit hypothesis for each trade type as soon as available, without waiting for exhaustive discovery. Carnac converts supported patterns into predictions, Joe decides, Warren applies approved limits, and Ben evaluates actual net outcomes and abstentions, refining or rejecting hypotheses. Keep discovery running alongside authorized paper learning. No new order permission, risk threshold, spending or live trading authorization.

Every handoff and completion report must state the result toward this objective, remaining evidence gap and next directly useful action. Preserve all existing risk, authorization, no-forced-trade, stock-holding and no-overnight/exercise-options restrictions, retention rules, trading suspension and spending limits. Nothing here grants order or restart authority.


These instructions supplement existing approved project rules, including docs/MIDAS_BEHAVIOR_RULES.md and docs/INVESTMENT_RULES.md. They do not authorize changes to trading policy, spending, or safety requirements. Resolve conflicts in favor of existing approved safety rules.

1. Read the assigned entry in [OpenIssues.md](OpenIssues.md), relevant plan requirements, repository/local status and overlapping open pull requests before beginning. Do not inventory unrelated work.
2. Never repeat completed work unless regression testing requires it.
3. Execute approved work packages without requesting intermediate approval.
4. Batch related code changes and tests into a single development session.
5. Use deterministic Python tools for calculations, validation and data processing.
6. Delegate suitable advisory tasks to local Ollama when available and validated.
7. If a dependency is unavailable, continue with independent approved work.
8. Batch targeted tests during development; run the full regression suite before declaring a work package complete. Compare known failures against the unchanged baseline and fix introduced or scope-relevant failures. Record unrelated failures once in OpenIssues.md without expanding the assignment. Required failing checks still prevent full acceptance or merge.
9. Commit completed work and update OpenIssues.md after each task and before ending a session; remove only verified completed items and retain remaining actions. Merge only after applicable acceptance criteria and current-head checks pass.
10. Preserve all paper-trading restrictions, data rules and spending limits.
11. Stop only when the assigned entry is complete, authorization is required, or no productive approved work within that entry remains. Do not automatically begin another assignment.
12. Retain completed-work evidence in commits and PR review; maintain only pending work, current dependencies and next action in OpenIssues.md.

## Resource allocation

- ChatGPT: planning, coordination and acceptance criteria.
- Scheduled tasks: GitHub development and progress monitoring.
- Codex: complex implementation and local testing.
- Ollama: validated repetitive advisory tasks, when accessible.
- Python: calculations and deterministic analysis.
- GitHub Actions: automated regression testing.
- Claude: independent review at major milestones.

Use low reasoning effort for simple edits and documentation, medium for routine implementation, and high for complex integration, order recovery and financial safety. Avoid using Codex for repeated status checks. These are guidance for session configuration, not a claim that the agent can change its own model settings.

## Mandatory Codex usage conservation — owner direction December 30, 2026

These are binding execution rules for every MIDAS worker using Codex. They supersede discretionary advice on conserving AI usage, but never override trading suspension, account/permission checks, mandatory protection, data licensing, spending or acceptance requirements. They apply to the current assignment and all successors.

1. **Execute first.** At session start read current AGENTS.md, the assigned OpenIssues.md entry and the exact handoff only; check the relevant worktree, saved process and checkpoint. If the approved program is already prepared and its prerequisites are verified, the first substantive action must be to launch or resume it. Do not repeat broad repository review, data inventory, completed design, or passing tests merely because a new Codex session began.
2. **AI is not the processing engine.** Python or another existing deterministic local program must perform loading, API pagination/batching, decoding, feature calculations, searching, replay, scoring, checkpointing and report generation. Codex must not ingest market rows, reason through individual calculations, or narrate the execution loop. Use existing scripts; no replacement code unless an actual necessary defect is demonstrated.
3. **Local work must outlive AI allowance.** For authorized deterministic offline computation, use the existing local execution environment and a verified launch method independent of the Codex conversation lifetime, when supported and permitted. A long-running job must not require an open AI turn or repeated AI polling. Keep private stdout/stderr logs, PID, command/config identity and checkpoint path. Verify the process actually started and subsequently advances its checkpoint; do not confuse launching with completion. If detachment is unavailable, identify that exact blocker and hand off the shortest approved local command; do not claim unattended execution. No AI-agent persistence to bypass usage limits, new scheduled tasks, runtime deployment, collector restart or orders are authorized by this rule.
4. **Checkpoint every completed unit.** Save actual results and the next cursor automatically after each completed day, batch or other smallest meaningful unit, including errors and partial progress. Resume only unfinished work; never restart from the beginning unless a documented invalidated checkpoint requires it. Keep prior results and raw/derived data private as required. Publish permitted outcome summaries after meaningful progress.
5. **Limit context and tool traffic.** For routine diagnostic/status output request only a compact summary (maximum 40 lines or 4 KiB per read, whichever is smaller); keep full logs locally and read only targeted excerpts when needed to diagnose a concrete failure. Never stream raw market data or entire long logs into the model. Batch independent checks; do not repeatedly poll unchanged status or wait in an AI reasoning loop while a deterministic job runs. Full regression remains mandatory for changed code under existing policy; use automated tests and concise results, not repetitive manual analysis.
6. **Stop repeating failed calls.** Preserve the first failure, inspect its exact cause and attempt at most one justified retry of the same operation after a concrete correction or changed prerequisite. If that fails, record the specific blocker and move to an independent approved path; no unchanged retries, speculative rewrites or rechecking the entire project. Mandatory protective actions and approved broker reconciliation protocols retain their existing retry behavior.
7. **Do not let one data path block another.** If FMP authentication, dated float or historical coverage is blocked, record the gap and immediately continue the authorized SPY offline replay when its prerequisites are satisfied. Do not manufacture stock eligibility or relax coverage checks. Use existing shared request locks and budgets; do not increase provider use or run competing writers.
8. **Reserve premium reasoning for decisions and defects.** ChatGPT handles independent design, review and GitHub work; Codex performs necessary local setup, execution and narrow defect repair. Use the lowest suitable available reasoning setting for simple tasks; do not claim the model can change its own setting. At the start/end of an assignment record actual remaining usage only if exposed by the interface, along with completed work and any interruption. Never estimate or invent a usage percentage. Keep the record concise.
9. **Acceptance is actual work, not another handoff.** A data-loading or replay task is not complete until verified records/results and checkpoint exist. Report WORKS separately from SUCCESSFUL (net profit), and distinguish a running job, completed local result, blocked job and unverified execution. If authorized deterministic work is running, the AI session may end without waiting; the local program, not an AI worker, carries on. At the next session recover the existing result before further work.

Any exception must be justified by a demonstrated defect, mandatory safety/authorization requirement, or unavailable prerequisite, recorded with evidence in the assigned queue entry. Do not use exceptions to restart completed work or extend scope. Existing owner authority and all paper/live holds remain binding.

## Work queue and continuity

The root [OpenIssues.md](OpenIssues.md) on main is the sole authoritative pending-work list for every worker. Use descriptive task names, scope, owner, priority, dependencies and acceptance, not numbered issue tickets. Do not create or reopen GitHub issues for routine project work, duplicate queues, or append a completed-work log. Existing issue history is reference only; PRs remain code review, not assignments. At each completed subtask remove its verified item, update remaining work and next action, commit and verify the current file on main. Preserve unverified work, mark blocked/deferred items explicitly, and never imply completion from code alone. Fetch the latest file before each update; coordinate concurrent edits by owner/section, serialize queue updates, preserve other workers' changes, and use checked fast-forward writes. ChatGPT manages priorities and resolves ownership conflicts. Do not overwrite another worker's work or claim inaccessible actions.

Never spend premium AI usage on work that ordinary code or a validated local model can reliably accomplish. Evaluate bulk API options before repeated individual requests. No new spending without authorization.

## Conversation continuity and handoff

Owner-approved December 23, 2026. Keep the active management and Codex development conversations clearly identifiable in the MIDAS project whenever the interface supports it.

- Name successive management conversations `MIDAS Management 001`, `MIDAS Management 002`, and so on; name successive local development conversations `MIDAS Codex 001`, `MIDAS Codex 002`, and so on. Number each sequence independently. Keep one current conversation per role rather than creating competing workstreams.
- Before a conversation becomes too large, preserve completed work and decisions in the appropriate GitHub documentation, commits and PRs; update and verify OpenIssues.md on main with current ownership, pending actions, dependencies and acceptance evidence. Preserve uncommitted local work and record its status without exposing private data or credentials.
- Prepare a concise successor handoff with the role, exact repository and relevant branch, current assignment and scope, latest verified evidence, unresolved limitations, next action and all applicable safety restrictions. Link to the authoritative repository records instead of copying the entire conversation or creating another work queue.
- In the successor conversation, read current AGENTS.md and OpenIssues.md, verify repository/branch status and ownership, and confirm the next action before resuming. Do not restart completed work or assume that an older handoff is current.
- Archive the predecessor only after the successor has been verified and relevant work is preserved. Never delete a conversation to make room. If the interface does not permit the worker to rename, create or archive conversations, give the owner the exact minimal manual steps; do not claim that those actions occurred.

GitHub, not conversation history, is the authoritative project record. A conversation transition never changes task ownership, trading suspension, risk policy, spending authority or the current work priority.

## Parallel worker coordination

Local Codex owns its assigned mechanical-engine/local implementation and data collection work. ChatGPT owns probability and learning development, coordination and acceptance; authorized automation may perform specifically assigned independent improvements, CI, documentation and review. OpenIssues.md is the shared queue. Before editing, inspect the assigned section, relevant open PRs, branches and commits. Record the worker, task, file scope, branch and starting commit in the assigned section when claiming work; update or release ownership at handoff. Do not edit another worker's active scope. Isolate concurrent changes only as necessary, fetch and check upstream changes before push or merge, and never force push. Queue entries are advisory, not atomic locks; if competing claims appear, stop editing that scope and coordinate with ChatGPT. Historical assignments do not supersede the current entry. No automatic takeover without verified handoff. Preserve all safety rules.

## Single integrated product and branch lifecycle

Owner-approved December 21, 2026. The following applies to ChatGPT, Codex, scheduled automation and all other contributors.

- `main` is the single authoritative integrated version of MIDAS. All workstreams converge into that product; no permanent separate probability, mechanical-engine or data-collection product branches.
- Start each assignment from the current `main` baseline. Use short-lived development branches or separate worktrees only where needed to isolate active changes, concurrent workers or unverified functionality. Preserve unfinished work and coordinate ownership before touching shared files.
- Integrate each independently usable increment promptly once applicable tests, acceptance criteria, current-main compatibility and review requirements pass. Do not accumulate unrelated completed work on a long-lived branch. A ready increment should not wait for completion of its entire workstream.
- At each handoff, identify which work is ready to integrate, which remains unverified, and the specific reason any branch must remain open. Review outstanding branches and pull requests, resolve overlapping changes with their owners, and prioritize consolidation rather than creating duplicate implementations.
- After merging, verify the integrated capability on `main`, synchronize local checkouts and dependent workstreams, and retire the temporary branch only after confirming all required changes are preserved. Never delete unmerged work, overwrite another worker's changes or force-push.
- The independent Webull data collector and shared probability engine must ultimately run from `main`. The collector requires verified authenticated read-only capture and applicable regression checks before integration. The existing research branch is temporary, not a second production baseline.
- Integration does not authorize trading, restart the suspended trading runtime, weaken safety controls, spend funds, or imply deployment or operational readiness. Preserve all existing acceptance and authorization requirements.

## Analytical market-data architecture

Follow the owner-approved unified analytical market data milestone in [the master project plan](docs/MASTER_PROJECT_PLAN.md). Parquet plus DuckDB is the target for historical and newly collected market data; relational transaction/control journals remain separate. Treat existing collector SQLite as staging. Do not interrupt collection, prematurely migrate/delete raw data, bypass retention or open reserved outcomes. Begin the storage milestone after stable verified local collection, in parallel with independent mechanical-engine development, and complete it before relying on unified data in integrated replay or operational learning. No spending or trading authorization implied.

## Current assignments

Read OpenIssues.md on main for live assignments and scope boundaries. Codex and ChatGPT work independently within their assigned entries; do not use the broad plan or historical issues as authority to expand work. Trading remains suspended and all safety/acceptance requirements apply.

## Mandatory GitHub interaction protocol

- Target exactly `lonniespears61/midas_touch`; default branch is `main`. Specify the intended ref and path. Never use unrestricted public search to locate this private repository.
- On access failure verify authenticated login, installation repository listing and permissions; distinguish 404/path/ref, authorization, rate limit and network errors. Do not infer disconnection from search failure or repeat identical failed calls without diagnosis.
- Before writes, verify current source, latest relevant commit, overlapping open PRs and assigned OpenIssues.md entry ownership. Follow parallel worker coordination above; use separate branches for implementation and preserve newer safety controls.
- Use current blob SHA for file updates; serialize writes to the same path. Verify returned commit and read back changed content. Never expose credentials.
- Run targeted and full regression tests as applicable; distinguish written, queued and executed tests. Verify CI results against the exact commit. Merge only after applicable checks and acceptance criteria pass; verify resulting main state. Never force push or delete unmerged work.
- Record actual changes, commit identifiers and verified tests in commit/PR evidence; record only outstanding errors, dependencies and next actions in the assigned OpenIssues.md entry. Continue independent approved work within that assignment rather than stopping at a recoverable error. Never claim a write, test, merge or local action that was not verified.
- Minimize API calls by batching supported reads where practical. No new spending or trading authorization is implied.

## Shared status and owner reporting

Coordination and reporting (updated December 21): OpenIssues.md is the sole current pending-work record. ChatGPT consolidates owner reporting from the current queue and verified product evidence; do not maintain another status ledger. Read the relevant entry and current refs, reconcile new evidence, distinguish deployed/verified capability from code or simulation, and update the queue after each task. Codex owns its assigned local implementation/deployment/validation; ChatGPT owns probability and learning development, coordination and acceptance; Lonnie owns direction and authorization. Owner-facing reports contain ONLY product capabilities and binary GREEN (verified ready/on schedule) or RED (not verified ready/off schedule), with concise capability limitation or required owner action where applicable. No test counts, commit IDs, file lists or engineering statistics in owner reports; retain these in technical handoffs. Report only meaningful capability/status changes or required owner action; critical failures still notify immediately. Preserve all safety and acceptance rules.

Owner direction December 25: apply [decision-oriented reporting and critical-alert requirements](docs/MIDAS_BEHAVIOR_RULES.md#reports-must-support-decisions-not-describe-activity) to every worker and owner-facing report. Report conclusions, limitations and next action/owner; keep diagnostics in technical evidence. No output-volume or test-count reporting. Critical alerts must be immediately actionable and recovery evidence explicit.

Owner direction December 26: Jimmy uses the concise executive-only daily format in the reporting rules, not an actor activity report. Actual trades, net dollars/returns, closing bank and closing positions require reconciled evidence. Workers exchange structured data continuously. Critical alerts remain immediate; weekly/monthly analysis is separate. Reserve Codex for narrowly scoped local access and implementation; ChatGPT handles independent GitHub work, review and CI. Preserve unfinished local edits at usage interruptions.
