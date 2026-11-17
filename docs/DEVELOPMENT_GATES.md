# Accepted development decisions — November 16, 2026

Build order: Cronkite, Carnac, Mr. Jones, Ben, Trader Joe, Felix, Warren, Barry. This is a development sequence, not a change to communication boundaries. Lonnie must see actual output, address issues, and approve advancing at each cumulative stage. Current authorized build: Cronkite alone.

Borrow useful BOAZ collection/replay/reporting mechanisms while retaining Midas's predictive approach. Do not introduce mandatory technical confirmation for entries.

Ben compares immutable timestamped predictions (direction, magnitude, timing, confidence, invalidation, rule version) with Jones observations. Track prediction accuracy separately from trading profit. Test suggested changes against a baseline and separate evaluation data. Lonnie approves active rule changes. Success definitions still need explicit agreement before scoring is implemented.

News Boy's existing trading-activity-day report includes only a concise Ben summary: "10 predictions evaluated; 5 successful." If Ben proposes rules, include each exact rule and a brief reason, awaiting Lonnie's approval. Those numbers are an example, not actual results.

Joe checks open positions at least every five minutes. This remains a requirement, not a deployed schedule. Shared rule storage and per-agent enforcement remain the intended design; current Cronkite settings reside in its own sources.json pending that shared implementation.
