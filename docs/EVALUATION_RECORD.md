# Midas evaluation record

Every accepted input, sampled rejection, output, decision, validation, risk decision, execution, outcome and cost receives a unique record. Each record contains its source agent, timestamp with timezone, rules version and parent input IDs.

## Evaluation

Ben scores each stored item and each observed single, pair and triple by the downstream final true-net result after fees, allocated fixed costs and actual incremental costs. Larger combinations are evaluated only after they recur; the system does not generate every mathematically possible combination. Only information timestamped before an output or market movement may be linked to it.

Cronkite must retain accepted signals and a sampled set of rejected signals so Ben can measure both inclusion and exclusion. Duplicated coverage is linked to its underlying source rather than counted as independent confirmation.

## Cost

Actual variable costs are charged when incurred. Fixed monthly costs are allocated across actual trading days. Costs already present in the monthly baseline are marked to prevent double counting. An unknown amount remains pending and is never treated as zero.

## Retention

Relevance is monitored rather than assumed from age alone. Open dependencies, incomplete evaluations, active-rule evidence and rollback evidence are retained. Expired useful detail is summarized; expired detail without learned value is deleted only after its dependencies are complete.

## Rule lifecycle

Evidence-backed changes that pass testing may activate immediately for paper evaluation and are shown to Lonnie for acknowledgment. They cannot automatically alter live-money rules.

