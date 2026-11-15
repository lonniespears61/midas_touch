# Current Midas architecture

Design checkpoint, November 15, 2026; not implemented behavior.

Cronkite sends news one-way to Carnac; Carnac sends forecasts to Trader Joe. Mr. Jones independently supplies market information to Joe and answers Joe's requests. Carnac and Jones do not communicate directly. Joe owns trade selection and ongoing position management. Warren owns risk; Felix owns administrative validation; Barry executes only. Required risk approval must accompany validated orders; precise closing-order risk routing remains unresolved.

Joe can act predictively without price confirmation and can take profit on unpredicted moves. Purchased options must be sold to close, not exercised; confirm fills and escalate failed execution through News Boy to Lonnie with confirmed outcomes returned to Joe. No duplicate unresolved orders.

Ben audits and tests improvements. Ops monitors health. News Boy delivers alerts and summaries. Sherlock investigates without delaying initial alerts. Mike coordinates and serves as user liaison, without replacing operational links.

Initial focus SPY 0DTE paper options; symbol scope must be configurable. Earlier recorded paper risk baseline: $500 and at most 20% of current equity per proposed trade including fees; total commitments within equity. Aggregate exposure/loss details and broker-specific exit cutoffs still require resolution.

See the root agent index for ownership, the decision checkpoint for detailed history, and PENDING_NOTES.md for open work. Current documents supersede conflicting earlier files preserved under history; existing prototype code is not proof of compliance.
