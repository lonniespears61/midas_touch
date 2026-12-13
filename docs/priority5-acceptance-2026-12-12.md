# December 12 paper acceptance record

**Decision — keep placement disabled.** No approval to use live accounts, replay orders, waive quarantine or spend funds. This evidence is for the Windows integration branch. It does not activate a schedule.

## Operator controls

A private Telegram reply of `ACK` to a specific delivered failure records receipt only. A standalone ACK does not identify the incident. From a process with the paired user's configuration, run `python -B -m midas_core.telegram_alerts --receipts EVENT_DB` against the existing event journal. A full update page or a missed/expired reply requires manual review. The integration test used a separate stopped supervisor with a synthetic failed event, real private Telegram delivery and no broker handlers. Restart produced no second send and no dispatch. The first owner ACK reached the paired chat without a Telegram reply link. It did not change the incident or stop.

### Manual anomaly holds

The local operator and paired Telegram owner must both participate. The Windows account and its private bot configuration are the local trust boundary. Keep tokens, challenge text, account IDs and raw journals out of source control. Use a trusted Windows account. This procedure assumes the bot and owner account remain under the owner's control.

1. Review the incident, the selected journal and the exact anomaly ID locally. Keep the supervisor stopped. Confirm that the exchange-session waiting period has expired.
2. Run `python -B -m midas_core.owner_authorization begin JOURNAL EVENT_ID` on the trusted PC. This replaces any prior challenge for the same hold.
3. Only if the owner approves that specific hold, send the displayed command privately to the paired bot within five minutes.
4. Run `python -B -m midas_core.owner_authorization confirm JOURNAL EVENT_ID` locally. The private verifier checks the paired sender, freshness and one matching challenge, then updates one release and consumes the challenge in a single SQLite transaction. It stores hashes and times. No automatic listener is installed.

A changed anomaly sequence, missing response, another sender, forwarded command or expired challenge cannot authorize release. Other holds and all counters remain intact. The paper factory rejects injected owner-reset callbacks. This is separate from decision-level trading permission. There is no Telegram command to arm the supervisor, approve a trade, resolve an order or reset the anomaly counter. Tests used fake private messages and isolated journals. No operational hold was released.

## Paper accounting and exposure

The trusted reconciliation reader must supply `capital_evidence` with verified USD amounts for `authorized`, `uncommitted`, `buying_power`, `held_risk`, `pending_risk` and boolean `coverage_verified`. Committed risk must equal held plus pending risk including costs, without credit for unrealized profit. Keep reservations until broker-confirmed closure or cancellation. Warren applies the approved 20% individual and 30% combined caps alongside the existing daily loss and account checks. The limits apply to entries. Existing covered-close validation remains in force. No production capital amount was assumed.

Use `fill_inventory(journal, account_key, account_id=verified_paper_id)` locally to reconstruct order fingerprints from the journal and the independently identified account. The report checks decision and signal references, snapshot, order terms, approval inputs, execution identity and terminal detail. This verifies the references and bound intent. It does not authenticate outside news or supply missing historical records. A legacy or mismatched chain cannot support a final Webull report. Supply a reconciled single-session population, complete USD settlement, explicit per-client charges, monthly bills, incremental costs and the exchange trading-day count to `closed_session`. No fee estimate is substituted for an actual charge.

A simulated same-day purchase at $0.05 and sale at $0.08 for one standard contract produced $3.00 gross. Two $0.25 charges, $1.00 of allocated bills and $0.15 incremental cost left $1.35 net. A broken Warren link and inconsistent fee evidence both prevented a final result. No actual profitability is inferred.

## Webull evidence

On December 12 at 15:18 UTC, the corrected history adapter queried the matched Individual Cash sandbox using exact client IDs and Eastern trading dates. November 18 had no matching order. The direct detail response was HTTP 417, OPENAPI_PARAM_ERR, with the order-not-present message. November 19 matched the expected cancellation with zero fills. No open orders or positions were observed. The original journal hash remained unchanged. A copied journal recorded one unresolved claim, two incomplete legacy chains and no fills. A handler-free cycle blocked at reconciliation. No actual net figure is available. The earlier recovery rehearsal is not applied.

Obtain a definitive broker disposition or explicit operator review of the evidence before a separate audited resolution. Retain the original duplicate guard. Do not infer permission from an empty history. See [Webull Trading API FAQ](https://developer.webull.com/apis/docs/trade-api/faq/) and [history reference](https://developer.webull.com/apis/docs/reference/order-history/).

## Priority 4

Ben revision `5e890c94` passed 37 selected research tests. DBN headers show SPY mappings on all 67 exchange dates and 24,270 same-day option contract-days with both calls and puts. Header coverage cannot establish intraday quote availability. Six independent strategies over 67 synthetic sessions produced 402 closed simulations matching expected costs. No historical price or outcome was decoded.

The earlier candidate omitted three dependencies. The expanded candidate adds `option_candidates.py`, `investment_metrics.py` and `replay_compare.py` to the prior file map. Its provisional digest is `30865cc1d7f25316d0c569f60eab55622ff4822eb933534366c52f891e425089`. Independent registration, vendor conversion rules, actual costs and a complete frozen input plan are pending. Neither candidate constitutes an independent freeze.

## Remaining acceptance

The isolated owner verification passed on December 12 at 23:24:58 UTC. It authorized only the test hold. Require in-session quote and position evidence, reconciled capital and cost inputs, actual verified lifecycle evidence and broker disposition. Keep the integration PRs in draft until the applicable review and evidence gates pass.

### Windows regression

The PR #27 integration at `b062734` passed 168 system, 102 agent and 10 synthetic research tests. The subsequent Priority 5 code tree `c5725bb83512d6d50ed8a3c4204332b8c76350c7` passed 174 system, 102 agent and 10 synthetic research tests without skips. Use `python -B -m unittest discover -s DIRECTORY` separately for tests, Warren, Joe, Felix, Barry, Ben, Cronkite, Carnac, Jones and research. The SDK environment ran the application suites and the NumPy environment ran research.

### December 12 follow-up on private receipts and research inputs

The supervisor sent one labeled MIDAS PAPER TEST failure at 22:01 UTC in an isolated stopped drill. The [Telegram reply prompt](https://core.telegram.org/bots/api#forcereply) opens a reply to the exact message. Use `python -B -m midas_core.telegram_alerts --drill-receipts TEST_DB` for this isolated journal. Production receipt checks reject test titles and the drill reader rejects production titles. Editing, forwarding or sending a standalone ACK does not prove receipt. A restart check made no broker calls or repeat sends. Telegram delivery alone is insufficient for acceptance.

The diagnostic converter in `research/p4_minute_inputs.py` accepts supplied minute records and a session-specific symbol map. [OHLCV timestamps](https://databento.com/docs/schemas/ohlcv) identify interval starts, so use the close only after a full minute. For [CBBO snapshots](https://databento.com/docs/schemas/bbo), use the interval end from ts_recv. A quote can be carried forward. The time of the last trade cannot prove bid/ask freshness. Keep quote age and strike availability unverified until separately established. Do not derive a point-in-time universe from the entire day's symbol map.

Windows results were 175 system tests, 102 agent tests and 13 research tests passed. Synthetic Databento DBN objects also round-tripped through the CSV reader from Ben 5e890c94 in summer and winter Eastern time. No reserved records were read. Before any real replay, register the chosen conversion code and freshness rules in the complete independently reviewed plan.

### Linked receipt and isolated owner test

Telegram delivered the paired owner's linked ACK for the 22:01 UTC test at 22:41:36 UTC. The drill journal recorded it at 22:44:15 UTC. Repeated reads after restart found exactly one receipt. The failure remained active and the stop stayed latched. No additional sends or broker dispatch occurred. The earlier standalone ACK remains unlinked.

The separate command `python -B -m midas_core.owner_drill` uses a new temporary journal. It accepts no operational journal argument. After the local prompt, send the displayed TEST ONLY text privately to the paired bot and press Enter locally within five minutes. Successful verification affects only a synthetic hold. Closing the test removes the temporary database. A production challenge now includes the resolved journal path in its binding. Copying a journal cannot carry a valid approval to a different path. Restart a pending challenge generated by an older revision.

### Settlement checks

Supply a verified fee entry even when a terminal cancellation has zero fills. A missing charge, a conflicting broker fee or a duplicate broker order ID prevents a final net figure. The synthetic $1.35 case becomes $1.30 when an additional cancellation has a verified $0.05 fee. The test makes no assumption about whether a broker actually charges for cancellations.

The follow-up Windows regression passed 177 system, 102 agent and 13 research tests without skips. The owner challenge tests used simulated messages. The linked alert ACK was verified against Telegram.

### December 14 readiness

Webull Trading API support was asked to trace the November 18 sandbox order and provide a secure channel for identifiers. No definitive disposition has been received. Keep the claim quarantined. The operational journal hash remained unchanged.

The [supervised quote check](paper-quote-verification.md#supervised-monday-check) rejected a Saturday invocation with exit code 1 and created no database. Before the session, verify the reviewed build and stop state. Check sandbox identity, unresolved orders, positions, capital, cost coverage and option permissions using read-only evidence. At the open, collect quote evidence. Keep preview and full order lineage as separate gates. No placement or automatic release is authorized.

In a synthetic idle session, $33 in monthly bills over 22 sessions produced −$1.50 net. Missing session count or cost records left net provisional. Operational net remains unverified.

Priority 4 used synthetic DBN records passed through the minute converter and Ben 5e890c94 across 67 dates and six strategies. All 402 round trips matched expected costs. A future SPY bar was excluded. Removing the final entry left one idle day charged per strategy. Removing the exit instead suppressed total net in all six. No reserved outcomes were read. Independent registration remains pending.

Windows regression for the supervised quote and idle-day changes passed all 295 tests across ten suites (180 system, 102 agent, 13 research). No tests were skipped.

### Sunday preflight, December 13

At 14:53:58 UTC the new read-only account probe matched the single journal account to one sandbox account. USD equity was positive. The response showed zero positions and zero open orders. A positions page with more results indicated but no cursor now fails the check. Refresh the observations on Monday using the [supervised procedure](paper-quote-verification.md#supervised-monday-check).

At 14:54 UTC the corrected history lookup again found no exact November 18 match. Detail returned HTTP 417 with OPENAPI_PARAM_ERR. The November 19 control matched its exact client ID and was cancelled with zero fills. Reconciliation on a temporary copy left one unresolved claim, two incomplete legacy chains and no recorded fills. The original journal hash was unchanged. Keep the quarantine. Net P&L remains provisional. No broker disposition, verified cost coverage, option permission, preview or placement authority follows from these observations.

Sunday Windows regression passed 298 tests with no skips (183 system, 102 agent, 13 research). Both isolated drill stops remained latched. The scheduled task invokes the separate paper monitor. These observations do not certify an operational supervisor.

### Rehearsal without the November 18 event

Run from this checkout in PowerShell. The test has no journal or account argument. Each case creates a fictional account, a temporary claims database and a separate event queue. Barry uses a mock SDK. The offline replay uses invented June session data and a simulated Monday clock for queue processing.

```powershell
& C:\Dev\midas_touch\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_paper_isolated_rehearsal.py -v
```

Both cases start with a synthetic November 19 cancellation. With the additional November 18 claim returning HTTP 417, reconciliation blocks both cycles. With that claim absent from the beginning, the analysis handler runs once, even when the same event is presented after reopening the queue. It simulates an entry and exit and a separate idle day with operating costs. A new unknown claim or an open order still blocks processing. Delayed exit data leaves performance unresolved.

All four tests passed. No claim resolution was inserted. No operational journal was connected to the test. This measures the effect of the missing event on offline processing only. It establishes neither broker execution readiness nor a basis for clearing the original quarantine.
