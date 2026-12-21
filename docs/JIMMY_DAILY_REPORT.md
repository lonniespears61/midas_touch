# Jimmy — daily three-part review

Owner-approved structure: Cronkite — what subjects/news did we find and report
that might have affected the market? Ben — what did we learn and what should
we do differently next time? Barry — what did we actually do?

`midas_core.jimmy_daily_report.build` composes a current exchange-day report
from existing private sources, with no Webull calls, orders, model changes or
new data collection. Read Cronkite's journal directly so actual discoveries
are visible even before Ben ingests them. Include the latest revision of
candidate stories detected today, preserving attribution and credibility;
do not assert impact, independent corroboration or actual outbound delivery
of an individual finding from the legacy outbox label. Bound the owner-facing
selection; the full evidence stays in the original journal. Reuse Ben's
session-aware prospective review, including delayed and unresolved evidence,
news research, and next-session recommendation. Use Barry's existing
read-only fill inventory, label cumulative quantities and actual timestamps,
and never infer zero account activity or realized/net profit from missing
records. Barry provides actions only. Trading remains suspended.

For a local preview, use verified private file paths and existing Python:

    python -B -m midas_core.jimmy_daily_report --ledger PRIVATE_LEARNING_DB --cronkite-journal PRIVATE_CRONKITE_DB --barry-journal PRIVATE_ORDER_DB

Supply the account key through MIDAS_REPORT_ACCOUNT_KEY only after local
account identity has been verified; never publish identifiers, credentials or
raw order records. Omit unavailable inputs; the corresponding section states
the gap. Use --test-only with synthetic evidence. Never mix fixtures with
operational sources. The CLI previews by default. Send only through the existing private operations journal as described below.

The operations caller must provide the verified latest supported equity
session close (offset-aware timestamp for this exchange day), not a fixed
regular-market close. Schedule a single review after that close, even with
no trades, and keep late results for subsequent reviews. Missing close
evidence or a still-open recorded session leaves the report a preview.
No new schedule is installed by this increment.

Reuse the existing private sender and send-once journal:
`deliver(report, db, now, sender, deliver_once)` calls the established
`launch_newsboy.deliver_once` with kind jimmy-daily and the existing
`TelegramAlerts` instance. Legacy MIDAS NEWSBOY prefix is retained solely
for transport compatibility; Jimmy is the owner-facing role. Reject
synthetic, preview or stale-day reports. Use one existing delivery journal;
do not automatically retry ambiguous sends or enable duplicate old reports.
The existing Telegram transport and runtime alert module have been consolidated
unchanged from the operations branch into main. The existing deliver_once helper
has been extracted to report_delivery.py without changing its send semantics.
When legacy operations branches are reconciled, import that shared helper
rather than maintaining a duplicate. No existing critical-alert schedule,
supervision or order logic is changed.

The local operations caller may run the same preview command with
`--send --delivery-journal EXISTING_OPERATIONS_DB --expected-close VERIFIED_OFFSET_AWARE_CLOSE`
after the last verified session. This opens the existing newsboy table in
read/write mode; it never creates a second database. It refuses a missing or
incompatible journal, synthetic/preview evidence, or a redundant legacy daily
or closing report for the date. Reuse the existing environment variables
MIDAS_TELEGRAM_BOT_TOKEN and MIDAS_TELEGRAM_CHAT_ID. No credential or account
value belongs in Git, arguments, logs or the report. Disable duplicate legacy
daily-report scheduling before enabling Jimmy. Existing 'sending' or
'unconfirmed' claims require local reconciliation, not automatic resend.
Verify scheduled identity, actual receipt and one-send behavior locally.
The actual Windows schedule, live credentials and delivery remain unverified.
Preserve immediate critical alerts independently of report delivery.

PR #34's legacy paper-specific report is superseded for the observation-only
milestone by this composer and the integrated Ben review. Preserve its
accounting and decision evidence for future reconciliation; no duplicate
active reporting schedule. No actual operational findings or notifications
are implied by synthetic regression tests.
