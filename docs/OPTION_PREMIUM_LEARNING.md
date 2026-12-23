# Option premium learning — independent research increment

This adapter reuses Pi's three-outcome estimator, Ben's immutable prospective
forecast/outcome ledger, durable rolling feedback, and shared exchange-session
clock. It makes no provider calls and has no execution path. Trading remains
suspended. No new subscriptions, raw data copies, or paid requests.

## Input boundary

Use only independently verified, in-scope same-day SPY or actual held options.
Supply the exact provider contract identifier, underlying, expiration, strike,
right, multiplier if known, verified feed, and actual supported session bounds.
This first increment conservatively restricts coverage to regular core sessions,
including early closes. Later-closing options require independently verified
calendar support; no assumed 16:15 close. Do not infer a holding from a quote.

Use actual completed-minute event endpoints and actual receipt timestamps.
A sampled quote with an intraminute timestamp is not silently rounded into a
minute endpoint. The collector interface must prove its event-time semantics,
price bases, delay, and coverage before integration. Missing or zero sides are
not positive endpoints; crossed quotes are rejected. Bid, ask, same-event
midpoint, and actual trade premium stay separate. A midpoint is not a fill.

## Forecast and feedback

Construct OptionPremiumLearning with the existing ProspectiveLedger and an
OptionContract. Normalize verified observations with observation() or quote().
issue() freezes an exploratory forecast while the reference is fresh and before
its target, within the verified session. The versioned pooled candidate uses
the existing supported horizon grid and bounded rolling window. No transfer
across exact contracts, feeds, price bases, or equity/option instruments.
An unsupported estimate abstains and can learn from a matured exact target.
accept() grades only the exact target, including delayed arrivals after the
session; learn() consumes outcomes using the shared rolling checkpoint. Reuse
the same private ledger; no duplicate learning database is necessary.

path() describes the observed premium path of an already frozen, matured
forecast using retained authorized minute observations. It reports observed
low/high and their first occurrence, endpoint premium change if known,
missing minute offsets, and observed directional reversal offsets. A plateau
preserves the last nonzero direction; a gap resets it. A known immutable
graded endpoint is reused and a conflicting endpoint is rejected. These
are observed minute extrema, not intraminute extrema or executable profit.
The caller must supply point-in-time eligible observations from the common
read interface. Path summaries are computed on demand, not another raw archive.

## Acceptance limits

Synthetic tests cover basis and contract separation, durable learning/restart,
late grading, gaps, reversals, known-target consistency, unavailable evidence,
expiry/admission and session bounds. Actual collector data semantics, option
history and coverage, delayed/repeated capture reconciliation, live integration,
retention, candidate feature comparison, and independent predictive validation
remain pending. The normalized endpoint adapter is not a deployed collector
consumer; the current local snapshot format must not be assumed to contain
exact minute endpoints. No operational readiness or profitability claim.
