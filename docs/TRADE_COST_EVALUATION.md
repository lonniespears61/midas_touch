# LEARN — trading costs and break-even evaluation

Reviewed December 30, 2026. Owner-authorized independent preparation for actual pattern evaluation. No order, account modification, additional expenditure, runtime change or new trading policy.

## Published source evidence (USD)
Webull's Trading API FAQ and general API FAQ direct users to the same broker trading fee schedule. For ordinary listed stock and standard SPY ETF options, standard commission is zero; SPY is not SPX/SPXW and the proprietary index-option charges are inapplicable to this scope. The retrieved Webull schedule lists:
- SEC sale fee: 0.0000206 times sale notional (sale proceeds, subject to actual broker interpretation, rounding and minimums). SEC advisory effective April 4, 2026 until a subsequent statutory rate change; do not apply this to earlier dates automatically.
- Listed equity CAT: 0.000003 per share per side; options CAT: 0.0003 per contract per side.
- Option regulatory charge: 0.02 per contract per side. Published notes identify Apex/on-exchange applicability effective July 1, 2026.
- FINRA TAF and OCC clearing rows currently display zero. FINRA's temporary October 1–December 31, 2026 holiday ends January 1, 2027; OCC's December clearing holiday ends on the first trading day of 2027. The Webull options TAF footnote also gives an older nonzero rate inconsistent with the temporary zero table. Do not assume permanent zero, infer customer rounding, or equate clearing-member rates to actual customer charges. Refresh the broker schedule and independently reconcile before each new effective period; earlier historical replay needs date-specific rates or explicitly labeled current-cost sensitivity rather than claimed actual historical cost.
- Select microcap/nanocap stock orders: 0.003/share, minimum 0.01 and maximum 50 per order. This may apply at entry and exit: use the symbol's broker-designated fee eligibility, not the FMP float/price screen as a substitute. At 100 shares this is 0.30 each side, 0.60 round trip when both apply. For partial/multiple orders the order-level minima and caps must be respected. Equity algo and direct routing charges are separately listed; verify routing applicability rather than assume zero. OTC, foreign settlement, margin/borrow, oversized options and other special fees not modeled by these examples. No new eligibility rule.
- A fee schedule is evidence of a published estimate, not proof of account-specific fee pass-through, clearing model, exact fill-level rounding, or paper simulator behavior.

Sources checked December 30:
https://www.webull.com/pricing
https://www.webull.com/pricing?tab=options
https://developer.webull.com/apis/docs/faq/
https://developer.webull.com/apis/docs/trade-api/faq/
https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2
https://www.govinfo.gov/content/pkg/FR-2026-09-23/html/2026-19392.htm
https://www.theocc.com/company-information/schedule-of-fees

## Reuse existing calculation
No new cost engine. Existing midas_core/trade_opportunity.py CostEstimate and assess, trade_pattern_research._net, and PR #107 actionability already accept versioned round-trip fees, extra slippage and operating allocation in dollars for an explicit quantity. For long buy/sell:
- N = whole shares, or 100 times standard option contracts (independently verify actual multiplier).
- A = actionable entry ask, B = actionable exit bid; spread is already reflected by crossing these sides. Additional slippage excludes this spread.
- Estimated net = N*(B-A) - C, C = estimated fees + extra slippage + estimated operating allocation.
- Constant-cost break-even exit bid = A + C/N; strictly profitable requires B above it. For a specified net dollar target G, B >= A+(C+G)/N. Use verified tick increment: equality is zero profit, and a target must be rounded upward to a valid price. If fees vary with proceeds/order, recompute C at each candidate exit or solve the corresponding fee equation; never reuse a fee estimate for a materially different size/price/date/routing scenario. Do not extrapolate fillability from price arithmetic.
- If starting from the recognition-time bid b, the required increase to break even includes (A-b) plus C/N. Do not subtract spread again in ask-to-bid profit. Timing, quote sizes, order delays and risk gates are separate. No fixed movement, quantity or mandatory trade is approved.

## Worked research checks
Illustrative December 30 unrounded published-fee-only sensitivity (not a complete cost estimate): 100 fee-designated microcap shares, entry ask 2.00, exit bid 2.01, one buy and one sell. SEC 0.0041406, CAT 0.0006, microcap 0.60; subtotal 0.6047406; gross 1; residual 0.3952594 before other applicable fees/rounding/slippage/operating costs. Standard SPY option one contract, ask 0.08, exit bid 0.09: SEC 0.0001854, ORF 0.04, CAT 0.0006; subtotal 0.0407854; gross 1; residual 0.9592146 before other costs. TAF and OCC holiday treated as zero for this sensitivity only. Neither example is a trading recommendation or risk-approved size.

For an illustrative constant total cost of 1.00 on either N=100 example: stock break-even 2.01, option 0.09; respective exit bid for 10.00 net 2.11 and 0.19. Actual aggregate cost unknown; these demonstrate scaling, not expected results. Eight independent Decimal arithmetic assertions for these examples passed. Existing stock/option break-even, net expectancy, spread handling and unknown cost regression cases in tests/test_trade_opportunity.py remain reusable; no code changed and no new full repository regression was run for this documentation-only increment.

## Account-specific evidence still required
Webull documents a non-submitting order estimate endpoint POST /trading/orders/preview (https://developer.webull.com/apis/docs/reference/common-order-preview/). Verify supported SDK and response fields, selected account and paper-vs-live fee treatment before any local use. This is a proposed source of fee estimates, not a verified fee breakdown or permission to place orders. No endpoint call was made. Use existing authorized local read-only evidence and already incurred charges first; if needed, bounded preview-only verification after catalog handoff, including fee-designated and non-designated stocks and standard SPY options, quantity/price variations and January fee changes. Do not use submit/replace/cancel, do not bypass account/safety rules. Compare estimated charge to reconciled historical/authorized paper fill evidence when available; do not treat paper modeled charges as actual live charges.

Slippage and execution latency require observed eligible quotes and subsequently verified execution results, stratified by liquidity/session/size; sensitivity scenarios are not measured estimates. Fee rounding/minima, applicable symbol/routing charges and dated rates remain unverified for actual MIDAS account. Existing FINANCIAL_PERFORMANCE_BASELINE.md allocates actual monthly subscriptions, separately billed Codex and other costs across actual trading days, including no-trade days. The November 17 estimate of 20.59/month is historical only (21-day illustration: about 0.98/day; required post-trade-fee daily trading profit about 10.98 before further incremental costs). Current invoices/shared plan allocation unknown. Never allocate daily expense independently to every trade then subtract again; research allocation is explicit and provisional, final actual daily reconciliation once. Missing charges mean true net remains provisional. Use verified totals with existing CostEstimate; do not fill unknown with zero. Daily target remains 10 true net, no forced trades.

Status: GREEN public schedule review, break-even arithmetic and reusable existing code; RED actual account fee schedule/rounding, current billing, empirical slippage, complete cost model and realized net validation. Local evidence follows documented patterns per owner, alongside FMP verification. No production change or duplicate cost calculation.
