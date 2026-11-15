# Midas Touch — Pending Notes

This is the parking lot for unresolved questions, deferred work, and issues to revisit. Move resolved decisions into [ARCHITECTURE.md](ARCHITECTURE.md) and mark them closed here. Do not mistake planned features for implemented features.

## Open decisions
- [ ] Choose Cronkite's initial news, official filing, and social-media sources, considering access, reliability, latency, and cost.
- [ ] Decide polling/streaming frequencies and alert latency targets after measuring available sources.
- [ ] Define exact compact alert and forecast message schemas.
- [ ] Observe real storage volume before setting testing retention or live cleanup periods.
- [ ] Define how to handle broken/edited source links and minimal decision snapshots.
- [ ] Establish market-data and historical options bid/ask sources and their costs/licensing.
- [ ] Define realistic historical replay methodology, including original publication times, first detection, and market prices available at each decision point.
- [ ] Confirm existing portfolio holdings and how to read them securely; no portfolio trading authority implied.
- [ ] Define separate portfolio strategy rules and authorization gates for any future automated stock/ETF execution.
- [ ] Specify paper order lifecycle, exit rules, duplicate protection, persistence, and reconciliation.
- [ ] Define notifications, operational monitoring, and failure recovery.

## Implementation follow-up
- [ ] Check and reconcile existing Cronkite specs, including removing any independent-source minimum that would suppress a single viral report.
- [ ] Verify which prototype files actually exist and which tests pass; do not assume Barry execution or tests were committed.
- [ ] Integrate approved architecture and pending notes into the main branch through review/merge.
- [ ] Keep documentation synchronized with code as features are implemented.

## Policy
No fixed testing retention period yet. No real-money orders without separate explicit approval.
