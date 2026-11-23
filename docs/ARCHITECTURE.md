# Current Midas architecture

Design checkpoint, November 15, 2026; not implemented behavior.

For current rules and their implementation status, see the [Midas behavior rules](MIDAS_BEHAVIOR_RULES.md) and [investment rules](INVESTMENT_RULES.md).

Cronkite sends news one-way to Carnac; Carnac sends forecasts to Trader Joe. Mr. Jones independently supplies market information to Joe and answers Joe's requests. Carnac and Jones do not communicate directly. Joe owns trade selection and ongoing position management. Warren owns risk; Felix owns administrative validation; Barry executes only. Required risk approval must accompany validated orders; precise closing-order risk routing remains unresolved.

Joe can act predictively without price confirmation and can take profit on unpredicted moves. Purchased options must be sold to close, not exercised; confirm fills and escalate failed execution through News Boy to Lonnie with confirmed outcomes returned to Joe. No duplicate unresolved orders.

Ben audits and tests improvements. Ops monitors health. News Boy delivers alerts and summaries. Sherlock investigates without delaying initial alerts. Mike coordinates and serves as user liaison, without replacing operational links.

The initial focus is SPY 0DTE paper options. Symbol scope must be configurable. The planned starting paper balance is $500. Warren uses the actual current paper-account equity for each decision. A proposed trade, including fees, may use at most 20% of that equity, and total commitments must stay within equity. Aggregate exposure and loss limits and broker-specific exit cutoffs still require resolution.

See the root agent index for ownership, the decision checkpoint for detailed history, and PENDING_NOTES.md for open work. Current documents supersede conflicting earlier files preserved under history; existing prototype code is not proof of compliance.
