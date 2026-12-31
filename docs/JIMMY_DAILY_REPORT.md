# Jimmy — executive daily report

The December 26 executive-only owner direction supersedes the legacy three-part
Cronkite/Ben/Barry report. The December 31 owner clarification permits a concise
news subject and its measured market reaction. The daily message includes
verified stock and option purchases/sales (exact instrument, quantities and
amounts), realized net dollars and percentage, daily true net and bank return,
closing bank, open positions, RED/GREEN readiness, worker next action and any
owner action required. Unknown or unreconciled financial evidence is explicitly
unverified, never zero. Do not report cumulative journal quantities as today's
transactions. Critical alerts remain independent.

News: use the existing Ben news observation/probe ledger with frozen matched
market price endpoints, actual story subject, attributed source/status,
instrument, signed observed percentage change, window duration and end clock.
Show up to three distinct recent story/instrument reactions evaluated today;
label older stories. No routine unmeasured headlines, score statistics or
claims of causal impact; if none is evidenced, state that plainly. The
observed change is not a validated news trading advantage. No new data,
provider calls, model changes or trading authority. Technical worker evidence
remains in existing journals.

The current composer marks its message `Executive report v2` and its delivery
entry point rejects the old report shape. If an old three-part message still
arrives, the existing Windows task is executing stale or alternative code;
verify its actual command, checkout and imported module, then use the current
existing report composer in place. Do not create a competing schedule or
resend an already claimed daily report. Validate a local preview before
the next existing scheduled delivery. GitHub tests do not establish local
deployment or receipt. Trading remains suspended.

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
