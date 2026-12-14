# Windows paper runtime monitoring

The two watchdogs use the existing free Healthchecks.io check. A green signal means that the scheduled paper observation tasks have the expected evidence for the current time. It grants no trading authority. The watchdog has no broker client, queue handler, journal release, supervisor write or order path. The deployed forward tasks stay at `6915505`.

## Heartbeat and alerts

Use a simple one-minute period with 60 seconds of grace and Telegram DOWN and UP notifications. The earlier market-only cron expression does not cover off-hours outages. The ping URL alone cannot read or modify the remote configuration. A missing heartbeat targets roughly 120 seconds from last receipt, plus any provider and Telegram delay. Verify actual latency separately.

- **Midas Observer Watchdog** runs every minute at second 45 with a 30-second limit. It checks the critical task is running, verifies five scheduled jobs, reads SQLite in read-only mode, and signals success only on complete evidence. A failed assessment sends `/fail`.
- **Midas Critical Watchdog** starts at second 20 each minute. It polls scheduled task results and committed evidence about every 1.5 seconds for 55 seconds, with a 59-second hard limit. It sends `/fail` on the first fault it detects without waiting for the next heartbeat. There is a short gap between launches. It never signals recovery. A silent observer stall needs up to 210 seconds of position age to become stale. A missing PC heartbeat and a stalled observer are different incidents.
- Both tasks ignore overlapping launches and run as the signed-in owner with limited privileges. They POST empty bodies only to the fixed UUID endpoint on hc-ping.com over HTTPS. There are no redirects or URL logs. A four-second socket timeout and task limits isolate network delays. Only HTTP 200 with an OK body counts. Exit codes 0, 1 and 2 mean healthy or watching, detected failure, and delivery or configuration error respectively.

## Expected evidence

Times below are Eastern. No prices are expected overnight, on weekends, on exchange holidays or after an early close. The PC must stay awake and signed in. The existing independent five-minute PaperTrade monitor runs around the clock. Require a sandbox read no older than six minutes with no reported failure, holdings or open orders. A stale monitor, disabled task or nonzero task exit is a real incident even off hours. Pause the remote check before a deliberate PC shutdown or maintenance, then resume and verify a successful heartbeat.

Weekdays require startup by 08:33. On exchange days require the matched, flat preflight and its own inventory snapshot. Legacy inventory only proves a read. From 09:04 until close require recent Cronkite polling with at least one usable source. During the session require current flat positions without gaps, a sandbox observation, a prediction and abstention, verified fresh quotes and zero bar delay, Jones after warmup, linked research-only Joe and decision review records, and Ben output. The guard allows the observer to finish its writes while still detecting committed failures. The first heartbeat after opening or closing is due at second 45. Require a closing position read and by 18:04 a saved daily report with a matching sent receipt for each part. Never resend uncertain reports automatically.

## Deployment and verification

1. Run `tools/configure_watchdog.ps1` in PowerShell 7 on the owner's PC for initial setup or rotation. Enter the private UUID URL only in the masked prompt. The Windows user variable `MIDAS_HEALTHCHECKS_URL` holds a DPAPI ciphertext. Only the watchdog process needs cleartext. It rereads the user setting each launch. Do not put secrets in chat, logs, shell arguments, Git or task definitions.
2. Archive a tested revision into `%LOCALAPPDATA%\Midas\Watchdog\<full commit>` with the following paths. Verify archive bytes before installation.

```powershell
git archive --format=zip --output=$zip $sha midas_core/__init__.py midas_core/session_calendar.py midas_core/xnys_sessions.json midas_core/report_parts.py midas_core/observer_watchdog.py midas_core/runtime_watchdog.py midas_core/watchdog_windows.py tools/install_watchdog.ps1
Expand-Archive -LiteralPath $zip -DestinationPath $release
```

3. From that release, run `python -B -m midas_core.runtime_watchdog` without sending, then `./tools/install_watchdog.ps1` to stage disabled tasks. Use the project virtual environment. For an outage drill, use the dedicated check before activation or an isolated test check. Block only test-process connections, observe missing-ping DOWN and recovery UP, then simulate a failed worker and confirm the immediate pair separately. Do not interrupt the actual observer, disable Windows networking or insert drill data in the launch ledger.
4. Run the installer with `-Activate` after testing. Check `Get-ScheduledTask -TaskName 'Midas *Watchdog' | Get-ScheduledTaskInfo` after two minute boundaries. The critical job normally shows running at second 45. A guard-only failure may arrive before the heartbeat. Review actual evidence and preserve all stops.

The original `midas_core.observer_watchdog` command remains a cron-window diagnostic. Use `runtime_watchdog` for the scheduled deployment. See [Healthchecks schedules](https://healthchecks.io/docs/configuring_checks/) and [ping responses](https://healthchecks.io/docs/http_api/).
