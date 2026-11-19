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

## November 18 PaperTrade results

The local keys authenticated to the sandbox. Five accounts were available. Read-only checks on Individual Cash returned a readable balance, zero positions and zero open orders.

Webull listed the standard 100-share SPY January 15, 2027 $600 call. For the authorized integration test, Joe used labeled fixture inputs, Warren checked the paper account and fee allowance, and Felix validated the exact order. Webull previewed one buy-to-open contract at a $0.01 limit with $1.00 estimated cost and $0.05 estimated transaction fee. Placement returned HTTP 417. The diagnostic at the time retained only the placement HTTP status. The subsequent order-detail query returned HTTP 417 with `OPENAPI_PARAM_ERR`. History and open orders were empty and the position count remained zero.

The local journal is `webull-paper-orders.sqlite3` in the repository root. Reconcile Joe order `webull-paper-smoke-20261118-01` with that journal. Broker acceptance and cancellation still need verification. The automated tests exercise placement, status and cancellation with a simulated broker.

## November 19 PaperTrade launch

During regular hours the sandbox accepted one SPY January 15, 2027 $600 call at a $0.01 buy limit on Individual Cash. Warren and Felix approved Joe's labeled integration-test intent. The preview returned $1.00 estimated cost and $0.05 estimated fees. Barry observed PENDING, requested cancellation, and confirmed CANCELLED with zero contracts filled. History showed one order and the account had zero positions and zero open orders. The journal ID is `webull-paper-smoke-20261119-01`. The cause of the prior evening's HTTP 417 is still unknown.

The Windows scheduled task `Midas PaperTrade Monitor` runs `python -m midas_core.paper_monitor` every five minutes under the signed-in user from this checkout. Each pass stores the account position and open-order counts and the SPY one-, three- and five-minute bar summaries in `paper-monitor.sqlite3`. Check the latest timestamp and any failed read with `.\.venv\Scripts\python.exe -m midas_core.paper_monitor --status`. Use Windows Task Scheduler to disable or resume monitoring.

The next strategy milestone is a supervised paper session in which Joe records an intent from current Carnac and Jones inputs. Entry criteria, profit and loss exits, and the pre-expiry sell-to-close cutoff still need approved rules before unattended execution.

## November 19 connection recheck

At 12:23 p.m. Central the Individual Cash sandbox balance was readable, with zero positions and zero open orders. Jones returned SPY bars for all three monitored intervals. Webull also returned a two-sided quote for the January 15, 2027 SPY $600 call. Its quote timestamp was 12:08:24 p.m. Central and Webull reported a 15-minute delay. Use that timestamp when evaluating paper decisions or fills against the quote.

At 3:34 p.m. Central the local journal entry for the morning's paper test matched exactly one broker history order. Order detail and history both showed CANCELLED with zero contracts filled. A fresh monitor read again found zero positions and zero open orders. The most recent SPY bar was the 2:59 p.m. Central bar. All follow-up broker calls were read-only.
