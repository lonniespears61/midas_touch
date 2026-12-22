# Uses existing Windows task conventions. No trading tasks or secrets in arguments.
param([switch]$Enable)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = 'C:\Dev\midas_touch\.venv\Scripts\pythonw.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Existing Python environment missing' }
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$jobs = @(
    @{Name='Midas Market Data';Mode='market';Continuous=$false;Minutes=1},
    @{Name='Midas Continuous News';Mode='news';Continuous=$true;Minutes=1},
    @{Name='Midas Continuous Learning';Mode='learning';Continuous=$true;Minutes=1},
    @{Name='Midas Observation Health';Mode='check';Continuous=$false;Minutes=1},
    @{Name='Midas Jimmy Daily';Mode='report';Continuous=$false;Minutes=5}
)
foreach ($job in $jobs) {
    $existing = Get-ScheduledTask -TaskName $job.Name -ErrorAction SilentlyContinue
    if ($existing -and $existing.Description -ne 'Midas independent observation services; no trading') { throw 'Conflicting task' }
    $trigger = New-ScheduledTaskTrigger -Daily -At '00:00:15'
    $repeat = New-ScheduledTaskTrigger -Once -At '00:00:15' -RepetitionInterval (New-TimeSpan -Minutes $job.Minutes) -RepetitionDuration (New-TimeSpan -Days 1)
    $trigger.Repetition = $repeat.Repetition
    $triggers = @($trigger)
    if ($job.Continuous) { $triggers += New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name) }
    $limit = if ($job.Continuous) { [TimeSpan]::Zero } else { New-TimeSpan -Seconds 110 }
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -WakeToRun -ExecutionTimeLimit $limit -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    $action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument ('-B -m midas_core.observation_ops '+$job.Mode)
    Register-ScheduledTask -TaskName $job.Name -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Midas independent observation services; no trading' -Force -ErrorAction Stop | Out-Null
    if (!$Enable) { Disable-ScheduledTask -TaskName $job.Name | Out-Null }
}
