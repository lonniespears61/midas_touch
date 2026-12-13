# Windows observer watchdog

The independent task samples the existing launch ledger in read-only mode. It has no broker client, trade authority or supervisor writes. Its only network destination is the Healthchecks UUID ping endpoint. A green observation check says nothing about trade clearance, financial results, or whether a historical claim has been resolved. Leave all execution gates in force.

## Configuration

1. Use the owner's existing free Healthchecks.io project or free account. Create a check named Midas observer with cron schedule `* 9-15 * * 1-5`, timezone America/New_York, grace 60 seconds. Enable Telegram DOWN and UP notifications in the private owner chat and verify the integration. Do not buy an upgrade.
2. Set the UUID ping URL as the Windows user environment variable `MIDAS_HEALTHCHECKS_URL` through the Windows environment editor. Never paste the value into chat, logs, command lines, or task XML. Sign out and back in to refresh the task environment. Do not share the environment.
3. Use the isolated pinned watchdog directory. Test `python -B -m midas_core.observer_watchdog` without --send first. Results are idle, ok, fail, or delivery_failed. A missing secret cannot send anything. Keep the scheduled task disabled until configured and tested. Run once per minute at second 45 under the signed-in owner, ignore overlapping launches and enforce a 30 second task limit. Use `pythonw.exe -B -m midas_core.observer_watchdog --send`. A four-second socket timeout and independent process isolate the observer from requests. No payload is transmitted.
4. During the monitored window, confirm the first ping in Healthchecks. For a controlled drill use a separate test check and synthetic ledger away from production. Stop its heartbeat, time DOWN from the last ping, resume and verify UP. Repeat with outbound connectivity unavailable to the test process. Confirm both notifications in the owner's Telegram chat. Record actual times and acknowledgment without any secret. A mock result is insufficient.

## Behavior

The task is idle outside the cron window. During the 30-minute premarket period expect the same-day configured startup, matched flat sandbox preflight and an inventory snapshot. Legacy inventory is valid evidence of observation only. Holidays require the scheduled startup. After an early close require a closing position check. Pause the external check before deliberate maintenance or a planned weekday shutdown, then resume and verify a new ping. Keep the PC awake and signed in.

During regular hours require a completed positions, forward and Ben cycle, no open orders or holdings, valid sandbox quote checks at capture, zero reported bar delay and a Jones record after warmup. The next sample reports a detected failure via /fail. A clean subsequent cycle can recover. Three-minute observation cadence permits 210 seconds from position evidence to staleness. A missing PC heartbeat targets about two minutes from the last ping, not two minutes from an observer-only crash. The cron window ends before regular closing reconciliation and Newsboy delivery. Verify those separately.

References [Healthchecks schedules](https://healthchecks.io/docs/configuring_checks/) and [ping behavior](https://healthchecks.io/docs/http_api/).
