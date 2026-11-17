# 12 Ben — Performance auditor

Status: first deterministic paper-performance review implementation; not a deployed background agent.

## Responsibilities
Review predictions, decisions, fills, outcomes and process quality. Track closed trades, winning-trade percentage, average win, average loss, payoff ratio and expectancy. Report trading profit separately from true net profit after the approved fixed operating cost and actual transaction fees. Paper and live performance are never combined.

The approved financial definitions and initial $10 true-net-per-trading-day objective are recorded in [the financial-performance baseline](../../docs/FINANCIAL_PERFORMANCE_BASELINE.md).

## Current implementation
`ben.py` accepts explicit prediction outcomes and trade records. Closed trades require gross realized P/L and actual fees. Open trades are counted but excluded from realized performance. Monthly operating cost is allocated across the actual exchange trading days covered and reconciles to one monthly deduction rather than one deduction per trade.

The readable summary includes the compact prediction result Lonnie requested, for example: “10 predictions; 5 successful.” Proposed rules must include their evidence and are always marked `awaiting explicit approval`.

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
- No automatic authority to change risk policy, strategy rules, cost assumptions or profit targets.
- No success claim before completed paper trades provide evidence.
- Paper and live performance are never combined.
- A suggested rule requires explicit approval and a versioned change.
- Retention details and the minimum evaluation sample remain open.

## Name origin
Benjamin Franklin; association recorded in earlier design discussion.
