# 12 Ben — Performance auditor

Status: deterministic paper-performance evaluator; not a deployed background agent.

## Current implementation

Ben independently scores completed Carnac direction predictions from recorded market prices, audits Joe decisions and trades, and preserves lineage. It validates the shared input/output record, aggregates every observed single, pair and triple signal combination by final true-net result, and keeps prediction accuracy, decision outcome and trade profitability separate.

True net deducts trade fees, allocated fixed operating cost and actual incremental costs. Unknown costs remain pending rather than becoming zero. Paper and live records cannot mix.

Retention logic protects open dependencies, incomplete evaluations, active-rule evidence and rollback evidence. Expired useful detail is summarized; expired detail with no learned value is eligible for deletion.

A rule change must cite known evidence and pass its test. It then becomes active immediately for paper evaluation with acknowledgment pending. It cannot change live-money rules automatically.

See [the shared evaluation record](../../docs/EVALUATION_RECORD.md) and [financial baseline](../../docs/FINANCIAL_PERFORMANCE_BASELINE.md).

## Boundaries

- Audit and paper-rule evaluation only; no trade decision or order access.
- No causal claim is required: usefulness is measured by future predictive and true-net results.
- Only information available before the decision or movement may be evaluated as an input.
- Larger combinations require recurrence; absent combinations are not brute-forced.
