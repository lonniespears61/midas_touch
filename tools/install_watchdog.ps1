# Execute from an isolated git archive after the notification drill.
[CmdletBinding()]
param([switch]$Activate)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$base = Join-Path $env:LOCALAPPDATA 'Midas\Watchdog'
if ((Split-Path $root -Parent) -ne $base -or (Split-Path $root -Leaf) -notmatch '^[0-9a-f]{40}$') {
    throw 'Expected a pinned watchdog release'
}
$bin = 'C:\Dev\midas_touch\.venv\Scripts'
$python = Join-Path $bin 'pythonw.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Missing scheduled interpreter' }
$description = 'Midas read-only paper runtime watchdog'
$jobs = @(
    @{Name='Midas Critical Watchdog'; Second=20; Limit=59; Extra=' --guard'}
    @{Name='Midas Observer Watchdog'; Second=45; Limit=30; Extra=''}
)
foreach ($job in $jobs) {
    $old = Get-ScheduledTask -TaskPath '\' -TaskName $job.Name -ErrorAction SilentlyContinue
    $staged = $job.Name -eq 'Midas Observer Watchdog' -and $old.State -eq 'Disabled' -and
              $old.Actions.Arguments -eq '-B -m midas_core.observer_watchdog --send' -and
              $old.Actions.WorkingDirectory -eq (Join-Path $base '6a8c5aa0f3e8d189618a588be21ab3673d7033a8')
    if ($old -and !$staged -and $old.Description -ne $description) { throw 'Task name conflict' }
}
Push-Location -LiteralPath $root
try {
    & (Join-Path $bin 'python.exe') -B -m midas_core.runtime_watchdog
    if ($LASTEXITCODE -ne 0) { throw 'Dry run failed' }
    & (Join-Path $bin 'python.exe') -B -c 'from midas_core.watchdog_windows import protected_url; protected_url()'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot open protected check' }
} finally { Pop-Location }
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $owner -LogonType Interactive -RunLevel Limited
$start = Get-Date -Second 20 -Millisecond 0
if ($start -lt (Get-Date).AddSeconds(5)) { $start = $start.AddMinutes(1) }
foreach ($job in $jobs) {
    $at = $start.AddSeconds($job.Second - 20)
    $trigger = New-ScheduledTaskTrigger -Once -At $at -RepetitionInterval (New-TimeSpan -Minutes 1)
    $action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument (
        '-B -m midas_core.runtime_watchdog --send' + $job.Extra)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds $job.Limit) -Disable:(!$Activate)
    Register-ScheduledTask -TaskName $job.Name -TaskPath '\' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description $description -Force | Out-Null
    Get-ScheduledTaskInfo -TaskName $job.Name -TaskPath '\' | Select-Object TaskName,NextRunTime
}
