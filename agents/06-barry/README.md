# 06 Barry — Paper execution

`barry.py` provides deterministic execution records for local simulations. The Webull adapter in `webull_paper_orders.py` uses the same approval check for sandbox submissions.

### Check the connection

Run the read-only diagnostic from the repository root using the local environment. It reads `WEBULL_APP_KEY` and `WEBULL_APP_SECRET` and accepts either a locally configured `WEBULL_ACCOUNT_ID` or an account class that identifies one sandbox account.

```powershell
.\.venv\Scripts\python.exe -m midas_core.webull_paper --account-class INDIVIDUAL_CASH
```

### Submit and reconcile an approved paper intent

Paper placement remains blocked pending the operational checks in the [review brief](../../docs/claude-review-handoff.md). The following describes the implemented adapter contract.

1. Set the authorized paper order's `execution_origin` to `webull_paper` before binding the intent. Select the intended paper account explicitly. Put its ID in `paper_account_id` and the OCC option symbol in `contract_id` before calling Joe's `create_order_intent`. Pass the resulting intent to Warren and Felix. Warren's proposed cost and fee allowance must cover the preview for a buy.
2. Construct `WebullPaperOrders(account_id, database_path)` with a shared on-disk SQLite journal. Call `submit(execution_id, timestamp, order, validation, risk_decision)`. Barry previews a single-leg day limit order, claims Joe's order ID, and sends the same payload to the PaperTrade placement endpoint. A successful return records submission. Use order detail to establish fills.
3. Call `status(order_id)` to read Webull's current status, fill details and reported commission. Call `cancel(order_id)` to cancel an open order and read its status again. A pending cancellation requires a subsequent status check.
4. After a restart or an uncertain placement response, reopen the same journal and query the original order. Keep its claim while reconciling order detail, history, positions and open orders. The journal prevents a second placement for the same account and Joe order ID.

## Name origin
Barry Allen (The Flash). Confirmed by Lonnie on December 7, 2026.
