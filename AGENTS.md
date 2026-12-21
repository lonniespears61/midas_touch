# Midas development efficiency rules

These instructions supplement existing approved project rules, including docs/MIDAS_BEHAVIOR_RULES.md and docs/INVESTMENT_RULES.md. They do not authorize changes to trading policy, spending, or safety requirements. Resolve conflicts in favor of existing approved safety rules.

1. Read the assigned issue, relevant current plan requirements, repository/local status and overlapping open pull requests before beginning. Do not inventory unrelated work.
2. Never repeat completed work unless regression testing requires it.
3. Execute approved work packages without requesting intermediate approval.
4. Batch related code changes and tests into a single development session.
5. Use deterministic Python tools for calculations, validation and data processing.
6. Delegate suitable advisory tasks to local Ollama when available and validated.
7. If a dependency is unavailable, continue with independent approved work.
8. Batch targeted tests during development; run the full regression suite before declaring a work package complete. Compare known failures against the unchanged baseline and fix introduced or scope-relevant failures. Record unrelated failures in their existing issues without expanding the assignment. Required failing checks still prevent full acceptance or merge.
9. Commit completed work and update project status before ending a session. Merge only after applicable acceptance criteria and current-head checks pass.
10. Preserve all paper-trading restrictions, data rules and spending limits.
11. Stop only when the assigned issue is complete, authorization is required, or no productive approved work within that issue remains. Do not automatically begin another issue.
12. Maintain a concise handoff containing completed work, test results, unresolved issues and the next executable task.

## Resource allocation

- ChatGPT: planning, coordination and acceptance criteria.
- Scheduled tasks: GitHub development and progress monitoring.
- Codex: complex implementation and local testing.
- Ollama: validated repetitive advisory tasks, when accessible.
- Python: calculations and deterministic analysis.
- GitHub Actions: automated regression testing.
- Claude: independent review at major milestones.

Use low reasoning effort for simple edits and documentation, medium for routine implementation, and high for complex integration, order recovery and financial safety. Avoid using Codex for repeated status checks. These are guidance for session configuration, not a claim that the agent can change its own model settings.

## Work queue and continuity

The GitHub open issues list is the single authoritative work queue. Each approved assignment has one issue containing scope, dependencies, completion criteria, current evidence and next steps. Update that issue directly; use pull requests for code review, not a second queue. Do not maintain parallel work-queue or status files, duplicate checklists in unrelated issues, or invent approval. Read the assigned issue and relevant dependencies, not the complete historical comment ledger. Verify current state before acting, coordinate concurrent changes through branches and current commit identifiers, and never overwrite another worker's changes. Record actual commits and tests, distinguish assumptions from verified facts, and do not claim inaccessible local work was performed.

Never spend premium AI usage on work that ordinary code or a validated local model can reliably accomplish. Evaluate bulk API options before repeated individual requests. No new spending without authorization.

## Parallel worker coordination

Local Codex owns its assigned mechanical-engine/local implementation and data collection work. ChatGPT owns probability and learning development, coordination and acceptance; authorized automation may perform specifically assigned independent improvements, CI, documentation and review. GitHub issues are the shared queue. Before editing, inspect relevant open PRs, assigned issue and latest relevant comments, branches and commits. Record worker, issue, branch, file scope and starting commit in an issue comment; use ownership labels where available. Do not edit another worker's active scope. Use separate branches, fetch and check upstream changes before push or merge, never force push, and release ownership with a handoff comment when finished. Comments and labels are advisory, not atomic locks: if ownership is ambiguous or competing claims appear, stop editing that scope and choose independent work. Respect current ownership of active PRs; historical assignments do not supersede the current task issue. No automatic takeover of abandoned claims without verified handoff. Preserve all existing safety rules.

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

## Current assignment boundary (December 21, 2026)

Codex: [issue #47](https://github.com/lonniespears61/midas_touch/issues/47), independent read-only Webull collector only. Preserve the reported successful local SPY capture and compatibility fixes; reuse existing code and verify missing capabilities. No trading runtime restart, paper or live orders, unrelated PR work, prediction/learning changes, Parquet/DuckDB migration, broad research or spending. The former trading launch roadmap in issue #11 is deferred, not a task to execute. ChatGPT proceeds independently on probability/learning. The current task issue defines the narrow implementation checklist; project-wide safety and required checks remain binding. Do not use a broad plan milestone as permission to expand the task.

## Mandatory GitHub interaction protocol

- Target exactly `lonniespears61/midas_touch`; default branch is `main`. Specify the intended ref and path. Never use unrestricted public search to locate this private repository.
- On access failure verify authenticated login, installation repository listing and permissions; distinguish 404/path/ref, authorization, rate limit and network errors. Do not infer disconnection from search failure or repeat identical failed calls without diagnosis.
- Before writes, verify current source, latest relevant commit, overlapping open PRs and assigned issue ownership. Follow parallel worker coordination above; use separate branches for implementation and preserve newer safety controls.
- Use current blob SHA for file updates; serialize writes to the same path. Verify returned commit and read back changed content. Never expose credentials.
- Run targeted and full regression tests as applicable; distinguish written, queued and executed tests. Verify CI results against the exact commit. Merge only after applicable checks and acceptance criteria pass; verify resulting main state. Never force push or delete unmerged work.
- Record actual changes, commit identifiers, verified test results and precise unresolved errors in the assigned issue. Continue independent approved work within that assignment rather than stopping at a recoverable error. Never claim a write, test, merge or local action that was not verified.
- Minimize API calls by batching supported reads where practical. No new spending or trading authorization is implied.

## Shared status and owner reporting

Coordination and reporting (updated December 21): the assigned GitHub issue is the authoritative task, ownership, evidence and capability status record. ChatGPT consolidates owner reporting from those issues; no parallel status ledger is required. Read the relevant task and current refs, reconcile new evidence, distinguish deployed/verified capability from code or simulation, and record changes promptly. Codex owns its assigned local implementation/deployment/validation; ChatGPT owns probability and learning development, coordination and acceptance; Lonnie owns direction and authorization. Owner-facing reports contain ONLY product capabilities and binary GREEN (verified ready/on schedule) or RED (not verified ready/off schedule), with concise capability limitation or required owner action where applicable. No test counts, commit IDs, file lists or engineering statistics in owner reports; retain these in technical handoffs. Report only meaningful capability/status changes or required owner action; critical failures still notify immediately. Preserve all safety and acceptance rules.
