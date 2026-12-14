# Run from a verified, local git archive. The existing observer release is unchanged.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ((Split-Path $root -Parent) -ne (Join-Path $env:LOCALAPPDATA 'Midas\Operations') -or
    (Split-Path $root -Leaf) -notmatch '^[0-9a-f]{40}$' -or (Get-TimeZone).Id -ne 'Central Standard Time') {
    throw 'Expected a pinned release and Windows Central time'
}
$python = 'C:\Dev\midas_touch\.venv\Scripts\pythonw.exe'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath "$root\midas_core\session_operations.py")) {
    throw 'Missing session operations files'
}
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $owner -LogonType Interactive -RunLevel Limited
$plan = @(
    @{Name='Midas Session check'; Mode='check'; At=@('07:20:00')},
    @{Name='Midas Session morning'; Mode='morning --send'; At=@('08:31:08')},
    @{Name='Midas Session close'; Mode='close --send'; At=@('12:07:00','15:07:00')}
)
foreach ($job in $plan) {
    $prior = Get-ScheduledTask -TaskName $job.Name -TaskPath '\' -ErrorAction SilentlyContinue
    if ($prior) { throw ('Existing session task, preserve its logon settings: ' + $job.Name) }
    $triggers = foreach ($time in $job.At) {
        if ($job.Name -eq 'Midas Session morning') {
            New-ScheduledTaskTrigger -Once -At ([datetime]::new(2026,12,14,8,31,8))
        } else {
            New-ScheduledTaskTrigger -Daily -At $time
        }
    }
    if ($job.Name -eq 'Midas Session check') {
        $logon = New-ScheduledTaskTrigger -AtLogOn -User $owner
        $logon.Delay = 'PT1M'
        $triggers = @($triggers, $logon)
    }
    $action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument (
        '-B -m midas_core.session_operations ' + $job.Mode)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 2)
    Register-ScheduledTask -TaskName $job.Name -TaskPath '\' -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Midas paper session diagnostics and private reporting only' | Out-Null
    Get-ScheduledTaskInfo -TaskName $job.Name -TaskPath '\' | Select-Object TaskName,NextRunTime
}
