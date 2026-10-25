# Task Scheduler tasks that keep the free-tier autopilot (D-109) and the live provider monitor
# (D-107) running outside the Claude app (jobs started from the app die with its session).
# Current user, only while logged on, no password stored; a second instance is ignored.
#   powershell -ExecutionPolicy Bypass -File scripts\autopilot_task.ps1 -Action install
#   powershell -ExecutionPolicy Bypass -File scripts\autopilot_task.ps1 -Action remove
param([ValidateSet("install", "remove", "status")][string]$Action = "status")

$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\pythonw.exe"
$tasks = @{
    "CASCADE autopilot"        = @{ Args = "`"$root\scripts\autopilot.py`""; Minutes = 30 }
    "CASCADE provider monitor" = @{ Args = "`"$root\scripts\provider_watch.py`" --once"; Minutes = 360 }
}
foreach ($name in $tasks.Keys) {
    if ($Action -eq "remove") {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
        Write-Output "removed '$name'"
        continue
    }
    if ($Action -eq "install") {
        $t = $tasks[$name]
        $act = New-ScheduledTaskAction -Execute $py -Argument $t.Args -WorkingDirectory $root
        $logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
        $every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
            -RepetitionInterval (New-TimeSpan -Minutes $t.Minutes) -RepetitionDuration (New-TimeSpan -Days 30)
        $set = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
            -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
        $prin = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $name -Action $act -Trigger $logon, $every -Settings $set -Principal $prin `
            -Description "CASCADE background job. Remove: scripts\autopilot_task.ps1 -Action remove" -Force | Out-Null
        Write-Output "installed '$name'"
    }
}
Get-ScheduledTask -TaskName "CASCADE*" -ErrorAction SilentlyContinue | Select-Object TaskName, State | Format-Table -AutoSize
