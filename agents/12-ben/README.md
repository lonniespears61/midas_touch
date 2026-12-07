# 12 Ben — Performance auditor

Status: deterministic paper-performance evaluator; not a deployed background agent.

## Current implementation

Ben independently scores completed Carnac direction predictions from recorded market prices, audits Joe decisions and trades, and preserves lineage. It validates the shared input/output record, aggregates every observed single, pair and triple signal combination by final true-net result, and keeps prediction accuracy, decision outcome and trade profitability separate.

True net deducts trade fees, allocated fixed operating cost and actual incremental costs. Unknown costs remain pending rather than becoming zero. Paper and live records cannot mix.

For each month's audit input, enter each expected bill in `monthly_bills` with a unique charge `id`, a `category` of `subscription`, `codex_usage` or `other`, and its Midas share in USD as `actual_amount`. Include plans and usage for development as well as operation. Use `null` while waiting for a bill or allocation. Record an explicit zero for a verified zero charge. Account for both subscriptions and separately billed Codex usage every month. When Codex is fully bundled, its cost is the Midas share of the subscription and the additional usage amount is zero. The [fixture input](examples/sample_input.json) illustrates the format with invented amounts.

Use the same full monthly bill list for each report covering dates within that month. Ben prorates those charges by covered trading days. Supply incremental `cost_records` only for the covered period. Older inputs with a single `monthly_operating_cost` still produce a provisional report. Replace that field with the itemized bills when available.

Retention logic protects open dependencies, incomplete evaluations, active-rule evidence and rollback evidence. Expired useful detail is summarized; expired detail with no learned value is eligible for deletion.

A rule change must cite known evidence and pass its test. It then becomes active immediately for paper evaluation with acknowledgment pending. It cannot change live-money rules automatically.

See [the shared evaluation record](../../docs/EVALUATION_RECORD.md) and [financial baseline](../../docs/FINANCIAL_PERFORMANCE_BASELINE.md).

## Boundaries

- Audit and paper-rule evaluation only; no trade decision or order access.
- No causal claim is required: usefulness is measured by future predictive and true-net results.
- Only information available before the decision or movement may be evaluated as an input.
- Larger combinations require recurrence; absent combinations are not brute-forced.

## Name origin
Ben Matlock. Confirmed by Lonnie on December 7, 2026.
