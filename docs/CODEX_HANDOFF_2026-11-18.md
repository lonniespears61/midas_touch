# Codex handoff — Midas Touch

Date: 2026-11-18
Repository: lonniespears61/midas_touch
Local folder: C:\Dev\midas_touch
Branch: main

## Authority and safety

- Paper trading only. No live-money trading is authorized.
- Webull application and replacement credentials are for PaperTrade only.
- Never print, log, commit, or paste Webull keys into chat.
- Preserve any uncommitted local work. Inspect before pulling, merging, or editing.
- GitHub is the durable shared copy. Commit completed work promptly.
- Include infrastructure and data costs in true-net performance calculations.

## Current state

- The test suite previously reached 21/22 passing.
- The remaining Windows SQLite temporary-file lock was fixed by adding PaperOrchestrator.close() and context-manager support, and by closing it in tests/test_options_orchestrator.py.
- tzdata was added because Windows lacked the America/New_York zone data.
- A read-only Webull PaperTrade diagnostic was added at midas_core/webull_paper.py.
- Its tests are at tests/test_webull_paper.py.
- requirements.txt now declares tzdata and the official Webull Python SDK.
- The diagnostic reads accounts, balance, positions, and open orders. It does not place, replace, or cancel orders.

## Immediate task

1. Inspect the local repository state with non-destructive Git commands.
2. Compare local HEAD and working-tree changes with origin/main.
3. Preserve local changes, then safely synchronize the local folder.
4. Install/update dependencies in the existing .venv.
5. Run the entire test suite.
6. Configure the existing replacement Webull PaperTrade keys locally without exposing their values.
7. Run the read-only PaperTrade connection diagnostic.
8. Report the exact connection results and any blocker.
9. After read-only connectivity is proven, implement and test the paper-only preview/place/status/cancel chain with the existing Joe → Warren → Felix → Barry approval binding. Do not enable production endpoints.

## User requirements

- Goal: move from skeletons to continuously running and tested paper-trading connections.
- Joe checks open positions at least every five minutes.
- Never exercise options; sell before exercise/penalty.
- All inputs, outputs, agent combinations, results, and actual costs must be evaluated.
- Ben may suggest rule changes but must show the proposed rule for approval.
- Keep agent responsibilities separate and traceable.
