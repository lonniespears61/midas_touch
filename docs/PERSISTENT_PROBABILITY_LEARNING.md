# Persistent Pi/Ben probability feedback

The prospective evidence ledger now also holds Ben's processed-outcome cursor
and Pi's rolling per-profile, per-session outcome counts and decimal magnitude
sums. No broker calls or order path. No new market data or strategy activation.

Use PersistentLearning(ledger).learn(verified_session_ordinal) to consume a
bounded batch of recorded outcomes. A valid outcome enters its original session
bucket once, at actual evaluation/processing time, even after an abstention.
Expired-window outcomes remain graded in Ben's immutable evidence but cannot
enter the current model. Advance even on sessions with no observations.
Session ordinals must use a common verified exchange-session convention across
the ledger. An unavailable/future/incompatible session must not be fabricated.

Use issue(key, reference) to consume available outcomes and atomically freeze
Pi's next forecast in the same database, before the target. The method returns
issued, already_recorded (immutable retry), or catching_up (bounded backlog;
no forecast issued). It uses actual receipt/processing time. The caller must
supply a verified eligible reference and a versioned feature/pattern profile.
Session boundaries and target eligibility still require the collector adapter.
The estimator is shared with the existing in-memory RollingTally. It reads
only bounded session aggregates, not raw history per forecast. The checkpoint,
buckets and forecast issuance commit together; a failed write rolls all back.
Restart resumes the same cursor; do not mix synthetic and real evidence.

This is an integrated code capability, not deployment. The authorized collector
and common analytical interface, historical bootstrap, automatic candidate
generation and session/calendar checks, retention/corrections, independent
performance evidence, Cronkite news features and Jimmy's reporting still need
completion. No model has been selected or orders authorized.
