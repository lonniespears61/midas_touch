# Midas development efficiency rules

These instructions supplement existing approved project rules, including docs/MIDAS_BEHAVIOR_RULES.md and docs/INVESTMENT_RULES.md. They do not authorize changes to trading policy, spending, or safety requirements. Resolve conflicts in favor of existing approved safety rules.

1. Read the current development plan, repository status and open pull requests before beginning.
2. Never repeat completed work unless regression testing requires it.
3. Execute approved work packages without requesting intermediate approval.
4. Batch related code changes and tests into a single development session.
5. Use deterministic Python tools for calculations, validation and data processing.
6. Delegate suitable advisory tasks to local Ollama when available and validated.
7. If a dependency is unavailable, continue with independent approved work.
8. Run targeted tests during development and the full regression suite before declaring a work package complete.
9. Commit completed work and update project status before ending a session. Merge only after applicable acceptance criteria and current-head checks pass.
10. Preserve all paper-trading restrictions, data rules and spending limits.
11. Stop only when assigned work is complete, authorization is required, or no productive approved work remains.
12. Maintain a concise handoff containing completed work, test results, unresolved issues and the next executable task.

## Mandatory reuse-before-development rule — owner approved
Before authorizing or writing new code for any capability, investigate existing solutions in this order: (1) complete working systems, including BOAZ when accessible and permitted; (2) established open-source projects; (3) supported SDKs and libraries; (4) existing MIDAS code; (5) custom development only as a last resort. Consider complete reusable components before extracting individual pieces. The search order is not an obligation to adopt a larger system when a smaller supported component is a better fit. Evaluate compatibility, demonstrated functionality, safety, maintenance, licensing/permission, integration effort, and total cost. No new spending or weakening of approved restrictions.
For each assignment, record the requirement, candidates examined, reuse/configure/adapt/build decision and concise supporting evidence. If an existing solution meets the requirement, reuse it; if adaptation is needed, make the smallest justified change. Custom development requires documented evidence that available options cannot adequately satisfy the requirement, and PM acceptance before assignment. Do not repeat a completed search unless requirements or evidence change. Apply this rule to every phase and all AI workers (Chat, Work, Codex and any future worker), including broker connectivity, order handling, mathematics, storage and monitoring. Concentrate original development on requirements that existing solutions cannot meet. The burden of justification is on rebuilding, not reusing. This rule does not authorize implementation or restart during the owner-directed suspension.

### Mandatory copyright and license compliance
Respect copyright, software licenses, contractual data-use restrictions and intellectual property rights in every reuse decision. Before copying, adapting, integrating or redistributing third-party code, libraries, documentation, datasets or other assets, verify and record the source, applicable license or explicit permission, permitted uses and relevant obligations (including attribution, notices, modification disclosures and source-distribution requirements where applicable). Verify compatibility with MIDAS's intended use and distribution, including dependencies. Public availability, private repository access or AI-generated reproduction does not itself establish permission. If rights are absent, unclear or incompatible, do not copy or incorporate the material; obtain permission or choose a compliant alternative or independently implement permitted functionality without copying protected expression. Preserve required notices and license records. Apply this requirement to every worker and phase, including BOAZ, market data and AI-assisted code. No copyright or license exception may be assumed to save development time.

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

Maintain a concise work queue (docs/WORK_QUEUE.md when available) with approved tasks, dependencies, completion criteria and the next executable assignment. Until that file exists, use existing project status documents and GitHub issues as the authoritative queue; do not invent approval or duplicate tasks. Verify current state before acting, coordinate concurrent changes through branches and current commit identifiers, and never overwrite another worker's changes. Record actual commits and tests, distinguish assumptions from verified facts, and do not claim inaccessible local work was performed.

Never spend premium AI usage on work that ordinary code or a validated local model can reliably accomplish. Evaluate bulk API options before repeated individual requests. No new spending without authorization.

## Parallel worker coordination

Local Codex owns complex implementation, local tests, Webull integration and Ollama. Hourly automation owns independent GitHub improvements, CI, documentation and review. GitHub issues are the shared queue. Before editing, inspect open PRs, issue comments, branches and latest commits. Record worker, issue, branch, file scope and starting commit in an issue comment; use ownership labels where available. Do not edit another worker's active scope. Use separate branches, fetch and check upstream changes before push or merge, never force push, and release ownership with a handoff comment when finished. Comments and labels are advisory, not atomic locks: if ownership is ambiguous or competing claims appear, stop editing that scope and choose independent work. Local Codex has priority on PR #18 and #19 implementation; automation may review CI and report findings but must not modify those branches while Codex owns them. No automatic takeover of abandoned claims without verified handoff. Preserve all existing safety rules.

## Mandatory GitHub interaction protocol

- Target exactly `lonniespears61/midas_touch`; default branch is `main`. Specify the intended ref and path. Never use unrestricted public search to locate this private repository.
- On access failure verify authenticated login, installation repository listing and permissions; distinguish 404/path/ref, authorization, rate limit and network errors. Do not infer disconnection from search failure or repeat identical failed calls without diagnosis.
- Before writes, verify current source, latest relevant commit, open PRs and issue ownership. Follow parallel worker coordination above; use separate branches for implementation and preserve newer safety controls.
- Use current blob SHA for file updates; serialize writes to the same path. Verify returned commit and read back changed content. Never expose credentials.
- Run targeted and full regression tests as applicable; distinguish written, queued and executed tests. Verify CI results against the exact commit. Merge only after applicable checks and acceptance criteria pass; verify resulting main state. Never force push or delete unmerged work.
- Record actual changes, commit identifiers, verified test results and precise unresolved errors in the existing handoff. Continue independent approved work rather than stopping at a recoverable error. Never claim a write, test, merge or local action that was not verified.
- Minimize API calls by batching supported reads where practical. No new spending or trading authorization is implied.

## Shared status and owner reporting

Owner-approved coordination and reporting rule (Dec 13): Issue #11 is the shared assignment/ownership and evidence ledger; MIDAS_PROGRESS.md is the single consolidated capability and milestone status, maintained by ChatGPT automation. Both workers read latest issue handoffs, current refs and status before work or reporting; reconcile newer evidence, distinguish deployed/verified capability from code or simulation, and record changes promptly. Codex owns local implementation/deployment/validation; ChatGPT owns coordination, independent work and consolidated reporting; Lonnie owns direction and authorization. Owner-facing reports contain ONLY product capabilities and binary GREEN (verified ready/on schedule) or RED (not verified ready/off schedule), with concise capability limitation or required owner action where applicable. No test counts, commit IDs, file lists or engineering statistics in owner reports; retain these in technical handoffs. Report only meaningful capability/status changes or required owner action; critical failures still notify immediately. Preserve all safety and acceptance rules.
