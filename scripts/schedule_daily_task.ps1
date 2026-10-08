# Registers a daily task in Windows Task Scheduler to run the training commits script.
# Usage: Run in PowerShell as Administrator or standard user:
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_task.ps1

param (
    [string]$Time = "09:00"  # Format HH:mm (24-hour)
)

$TaskName = "CascadeDailyTrainingCommits"
$RepoRoot = Split-Path -Parent $PSScriptRoot

$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
}

$ScriptPath = Join-Path $RepoRoot "scripts\daily_training_commits.py"
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`" --min 160 --max 168 --push" -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Write-Host "Registering scheduled task '$TaskName' to run daily at $Time..." -ForegroundColor Cyan

try {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Automated daily training commits for Cascade repository" | Out-Null
    Write-Host "[SUCCESS] Task '$TaskName' registered successfully to run daily at $Time!" -ForegroundColor Green
    Write-Host "You can view or manage it anytime in Windows Task Scheduler (taskschd.msc)."
} catch {
    Write-Host "[ERROR] Failed to register scheduled task: $_" -ForegroundColor Red
}
