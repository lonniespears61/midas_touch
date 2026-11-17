# 12 Ben — Performance auditor

Status: deterministic paper-performance review implementation; not a deployed background agent.

## Responsibilities

Ben independently scores completed Carnac predictions from recorded market prices, audits Joe decisions and trades, preserves the evidence chain, and reports process quality. Prediction accuracy, Joe decision outcomes and trade profitability remain separate measurements.

Ben reports trading profit separately from true net profit after the approved fixed operating cost and actual transaction fees. Paper and live performance are never combined. The approved financial definitions and initial $10 true-net-per-trading-day objective are recorded in [the financial-performance baseline](../../docs/FINANCIAL_PERFORMANCE_BASELINE.md).

## Current implementation

`ben.py` accepts Carnac prediction records, completed market outcomes, Joe decision IDs, Jones observation IDs and trade records. It calculates directional prediction success from start and end prices rather than accepting a supplied success label. Carnac's current categorical magnitude labels are reported as `not-assessable` until Carnac emits a numeric target or range.

Closed trades require gross realized P/L and actual fees. Open trades are counted but excluded from realized performance. Monthly operating cost is allocated across the actual exchange trading days covered and reconciles to one monthly deduction rather than one deduction per trade. Expectancy remains valid for all-win and all-loss samples.

The report preserves linkage from Carnac's prediction and rules version through Jones observations and Joe's decision to the resulting trade. A rule change must cite known evidence and have a passed test. It then becomes active immediately for **paper evaluation**, with acknowledgment recorded as pending. Acknowledgment is not approval. Ben has no authority to change live-money rules automatically.

From the repository root:

```sh
python -m unittest discover -s agents/12-ben -p "test_*.py" -v
python agents/12-ben/ben.py \
  --input agents/12-ben/examples/sample_input.json \
  --output agents/12-ben/runtime
```

The bundled input and report are fixtures, not trading results.

## Boundaries

- Audit only; no trade decision, risk approval or order access.
- Passed, evidenced rule changes may activate automatically only for paper evaluation.
- Live-money rules, risk policy, cost assumptions and profit targets cannot change automatically.
- Paper and live performance are never combined.
- No success claim before completed paper evidence supports it.
- Retention details and the minimum evaluation sample remain open.

## Name origin

Benjamin Franklin; association recorded in earlier design discussion.
