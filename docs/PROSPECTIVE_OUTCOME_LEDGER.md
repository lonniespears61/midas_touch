# Prospective Pi/Ben outcome evidence

This increment adds an observation-only SQLite evidence ledger. It does not
connect a broker, issue orders, activate a model or start a service.

- Pi issues a frozen Forecast. Persist it before its target occurs along with
  the actual collector reference observation and its availability. The ledger
  records its own UTC commit-processing time and rejects retrospective new
  forecasts, conflicting forecast revisions and mixed provenance.
- Ben consumes exact completed-minute endpoint observations from the shared
  Market Data Service read interface. Match instrument/feed/price basis/session
  kind/session ordinal/target event timestamp, never arrival order or nearest
  price. Record receipt time and evaluation time separately. A quote or candle
  arriving late is useful for evaluating an earlier forecast; it does not
  become a current execution quote.
- Shared Pi scoring calculates direction, Brier and magnitude error from the
  immutable forecast; no model state is mutated by grading. A single atomic
  transaction records the endpoint and all matching grades, including
  abstentions. Duplicate deliveries/restarts do not create duplicate grades.
  Conflicting corrections require explicit reconciliation; original evidence
  is preserved. A missing target remains unresolved, not a failed prediction.
- Grade even after session end or a rolling learning window expires. Consumers
  must respect window expiry when incorporating the evidence into current model
  state. Read incremental outcomes by sequence; the consumer must commit its
  model checkpoint and processed cursor atomically. No entire-history scan per
  observation. Session-level point-in-time coverage distinguishes targets not
  yet due from due but unavailable, including later delayed grades.

The adapter must verify actual provider identity, authorized source, exchange
session calendar, completed bar, data quality and actual receipt, and must not
substitute a timestamp or price. A database is restricted to synthetic or
forward_observation provenance; historical replay is a separate path. Private
databases must remain outside Git and follow retention/licensing policy.
Clock injection is for controlled testing only. This increment supplies the
ledger and shared scoring, not deployed continuous forecasts or durable model
checkpointing, collector adapter, correction workflow, retention enforcement,
daily Jimmy delivery or evidence of actual market learning. Those remain
pending; do not use this ledger as a trading signal or production authorization.
