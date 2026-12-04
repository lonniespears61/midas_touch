# Independent review of the complete Midas system — December 4, 2026
Review the entire source tree, tests and current design documentation, not a diff, branch comparison or earlier PR. Consolidated code merged in PR #15 at caee2679dd62ebedc9ae5eea15c31586451c492f. All six GitHub workflow groups reported success on integration head f13a1a0 before merge. PR #12's origin restriction and expanded tests are present in the consolidated files despite different commit ancestry. PRs #12–14 are closed. No live trading.

Objective: unattended paper trading first, then evidence of repeatable $10 net per trading day after all expenses. Review each agent's actual implementation, end-to-end data and decision flow, math and time alignment, strategy assumptions, failure recovery, order safety, cost accounting, test coverage, processing efficiency, missing functionality, duplication and unnecessary complexity. Distinguish implemented, tested, and merely planned features. Independently identify issues; cite file and line, severity, evidence, proposed minimal correction, and tests needed. Do not change code or inspect reserved outcomes. Prioritize findings by effect on safety, correctness and launch readiness. Do not infer profitability from synthetic tests.

## Source map

| Review area | Start here |
|---|---|
| News, market signals and predictions | Cronkite, Mr. Jones and Carnac under `agents/`. Compare source collection, publication clocks, consolidation and independent forecast inputs. |
| Decisions, risk, validation and execution | Joe, Warren, Felix and Barry under `agents/`. Trace order origin and identity through approvals, the paper adapter, reconciliation and restart. |
| Runtime and position observation | `midas_core/orchestrator.py`, `event_worker.py`, `paper_runtime.py`, `paper_monitor.py`, and the position modules. The monitor reads account-scoped positions. The runtime cycle accepts injected handlers. A continuously deployed order executor is unverified. |
| Replay, measurement and accounting | `historical_import.py`, `historical_comparison.py`, `paper_session.py`, Pi and movement modules under `midas_core/`, plus Ben and `research/`. The importer accepts normalized CSV. Raw provider DBN mapping, event availability, calendar coverage and all-in costs need independent evidence. |
| Configuration and implementation gaps | Agent READMEs, rules, source lists, fixture JSON, workflow YAML and `.env.example`. News Boy, Sherlock, Ops and Mike have role documentation only. |

## Reproduce the offline tests

The December 4 archive check passed 175 tests in ten discovery directories with outbound network access blocked. This includes 85 system tests, 80 agent tests and 10 synthetic research tests, with zero skips. The six GitHub workflow groups refer to the merged integration PR. Use Python 3.12. Install `requirements.txt` and `requirements-research.txt` in a review environment. Leave the PaperTrade environment variables empty. From the source root, run each directory in its own process so agent module names resolve as intended. This PowerShell command works in the extracted ZIP.

```powershell
$testDirs = Get-ChildItem agents,tests,research -Recurse -Filter 'test_*.py' |
    Select-Object -ExpandProperty DirectoryName -Unique
foreach ($dir in $testDirs) {
    python -B -m unittest discover -s $dir -p 'test_*.py'
    if ($LASTEXITCODE -ne 0) { throw "Failed tests in $dir" }
}
```

The Webull SDK test intercepts transport. Research tests use invented inputs. The WP2H inventory command validates manifest sizes, checksums and acquisition metadata locally. Its CLI takes two private equity folder names from the operator. Archive integrity, provider billing, off-site backup and reserved outcomes are separate questions. Offline review requires no data delivery or broker connection.

## Outstanding operational checks

The November 18 paper order still has an unknown disposition. Keep its claim quarantined. Current zero-delay API quotes within the five-second limit and an actual paper fill and close still need evidence. The scheduled task invokes the read-only monitor. Keep paper placement disabled and live trading unauthorized. Account records, provider identifiers, licensed payloads, local journals and backups are outside the external archive. The archive includes all source, tests, synthetic fixtures, configuration templates and workflows. Historical research results concern development data only.
