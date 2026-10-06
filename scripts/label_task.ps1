# Registers / removes the Windows Task Scheduler task that keeps the label watchdog alive
# outside the Claude app (D-086). Runs as the current user, only while logged on (no password
# stored). Triggers: at logon + every 10 min; a second watchdog exits at once (single instance).
#   powershell -ExecutionPolicy Bypass -File scripts\label_task.ps1 -Action install
#   powershell -ExecutionPolicy Bypass -File scripts\label_task.ps1 -Action remove
param([ValidateSet("install", "remove", "status")][string]$Action = "status",
      [int]$Workers = 8, [int]$MinPer10 = 1)

$name = "CASCADE label watchdog"
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\label_watchdog.ps1"

if ($Action -eq "remove") {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "removed '$name' (a running watchdog keeps running until stopped)"
    exit 0
}
if ($Action -eq "install") {
    $arg = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -MinPer10 $MinPer10 -Workers $Workers"
    $act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg -WorkingDirectory $root
    $logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $every = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
        -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 30)
    $set = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    $prin = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $act -Trigger $logon, $every -Settings $set -Principal $prin `
        -Description "Keeps the CASCADE label watchdog running (restarts the label job). Remove: scripts\label_task.ps1 -Action remove" -Force | Out-Null
    Write-Output "installed '$name'"
}
Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue |
    Select-Object TaskName, State, @{n = 'LastRun'; e = { (Get-ScheduledTaskInfo $_).LastRunTime } },
    @{n = 'NextRun'; e = { (Get-ScheduledTaskInfo $_).NextRunTime } } | Format-List
