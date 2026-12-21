# 07 Jimmy — Owner communication (formerly News Boy)

Status: integrated daily report structure; local transport and deployment
verification pending.

## Responsibilities

One concise end-of-day review after the last verified supported trading
session, even without trades:

- Cronkite: subjects/news actually found and reported that might have affected
  the market, with attribution and uncertainty.
- Ben: evidence-supported learning and next-session recommendation.
- Barry: actual actions only; distinguish missing evidence from verified inactivity.

Immediate critical failure notifications remain separate and mandatory.
Reuse the existing private Telegram transport and durable send-once mechanism.
Do not wait for the daily review to report a critical failure.

## Boundaries

No trade decisions, order authority, inferred fills or fabricated findings.
No automatic trading restart. See
[Jimmy daily reporting](../../docs/JIMMY_DAILY_REPORT.md).
