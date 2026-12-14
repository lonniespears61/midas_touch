# Run from the versioned local deployment. No trading task or secrets in task definitions.
$ErrorActionPreference = 'Stop'
if ((Get-TimeZone).Id -ne 'Central Standard Time') { throw 'Requires Windows Central time' }
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = 'C:\Dev\midas_touch\.venv\Scripts\pythonw.exe'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath (Join-Path $root 'midas_core\launch_pc.py'))) {
    throw 'Missing observer or interpreter'
}
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$jobs = @(
    @{Mode='preopen'; At='07:30'; Every=0; Duration=0; Limit=3}
    @{Mode='news'; At='08:00'; Every=5; Duration=420; Limit=4}
    @{Mode='observe'; At='08:30'; Every=3; Duration=395; Limit=2}
    @{Mode='daily'; At='17:00'; Every=0; Duration=0; Limit=4}
)
foreach ($job in $jobs) {
    $name = 'Midas Forward ' + $job.Mode
    $existing = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
    if ($existing -and $existing.Description -ne 'Midas local forward observer and Newsboy') {
        throw "Conflicting task $name"
    }
    if ($existing -and $existing.Principal.LogonType -ne 'Interactive') {
        throw "Preserve the existing background logon for $name"
    }
    $trigger = New-ScheduledTaskTrigger -Daily -At $job.At
    if ($job.Every) {
        $repeat = New-ScheduledTaskTrigger -Once -At $job.At -RepetitionInterval (New-TimeSpan -Minutes $job.Every) -RepetitionDuration (New-TimeSpan -Minutes $job.Duration)
        $trigger.Repetition = $repeat.Repetition
    }
    $action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument ("-B -m midas_core.launch_pc " + $job.Mode)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes $job.Limit)
    Register-ScheduledTask -TaskName $name -TaskPath '\' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Midas local forward observer and Newsboy' -Force | Out-Null
    Get-ScheduledTaskInfo -TaskName $name -TaskPath '\' | Select-Object TaskName,NextRunTime
}
