# Priority 5 supervised walkthrough — Monday December 14, 2026

Baseline release: 6915505dd827d8a5515a239a782a873e06f109cb, draft PR #29. Do not replace the deployed observer solely to install this diagnostic. Windows 388/388 tests reported by Codex; independently checked CI system and separate SDK job logs. Actual paper lifecycle not yet accepted. Priority 4 independent strategy validation remains mandatory before activation.

All times Central. Keep placement disabled until every existing gate passes. No live orders, spending, account switch, journal repair, quarantine release, or automatic activation.

| Time | Action and required evidence |
| --- | --- |
| Before 07:30 | PC awake, online, signed in. Verify pinned release, four scheduled tasks, private credentials, stop state and correct paper-only account. |
| 07:30 | Read-only preflight: match journal account, verify USD balance, holdings and orders, then reconcile journal. Flat broker account does not clear a local unknown claim. November 18 remains quarantined. |
| 08:00 | Verify Cronkite feeds and timestamped Carnac outputs or explicit abstentions. |
| 08:30 | Confirm scheduled observer actually runs. Verify zero delay, current quote-event timestamps, exact option contracts and displayed sizes. Confirm completed Jones bars and position checks. |
| Before 09:00 | Verify actual option permission, unleveraged authorized capital, available funds, cost estimate with source, trusted ownership/account/risk readers, existing supervision and decision authorization. Complete independent Priority 4 validation and required claim disposition. Do not substitute estimates or a new account. |
| 09:00 | Review Joe's baseline proposal or explicit abstention; Warren review is diagnostic only. If any gate is unresolved, stay in observation mode. Do not force a trade or retry after the baseline window. |
| 09:05 and 09:10 | If a separately authorized paper entry actually filled, verify position and quote coverage at least every five minutes; otherwise verify observer checks and record no trade. |
| 09:15 | If an actual position exists, supervise fixed exit review. Missing executable bid or uncertain order requires immediate review, not a duplicate submission. No invented fill. |
| 15:00 | Reconcile positions, orders, terminal fills and charges; verify daily operating bills and incremental costs. No final net if evidence incomplete. |
| 17:00 | Verify private Newsboy delivery, prediction grades, decisions, actual trades vs hypothetical results, costs, lessons and rule proposals; no automatic activation. |

## Read-only diagnostic

From the separately reviewed diagnostic branch, use the existing environment:

```powershell
python -B -m midas_core.priority5_readiness --ledger "$env:LOCALAPPDATA\Midas\Launch\launch.sqlite3"
```

This reads persisted records without network calls or database writes. A zero exit means the diagnostic could read the ledger, not acceptance or permission to trade. Quote freshness is checked at invocation, so a persisted three-minute-old sample is correctly blocked for execution purposes. A recent position check does not prove the entire day's coverage. Cost-input or reader presence is not verification. No account IDs, prices, credentials, or raw journals in the output.

## Acceptance record

Record in issue #11: release ID, scheduled startup, actual evidence timestamps and redacted counts, unresolved claims, actual position-monitor gaps, actual paper authorization/placement/status and position reconciliation (if permitted), final or provisional cost-complete Ben report, and private delivery status. Missing evidence remains unverified. The cold-start no-trade observation gate can be demonstrated independently, but it does not substitute for actual broker lifecycle or Priority 4. No profitability claim from tests. If the session cannot safely trade, record an honest abstention and continue monitoring.
