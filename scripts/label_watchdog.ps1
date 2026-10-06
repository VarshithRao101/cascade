# Label-run watchdog: restarts `cascade labels` when it died or got too slow.
# Checks every 5 min; restart if < $MinPer10 labels in the last 10 min (or no job running);
# at most one restart per 15 min; exits when the run has finished (log line "run ...").
# Start detached:  powershell -ExecutionPolicy Bypass -File scripts\label_watchdog.ps1
param([int]$MinPer10 = 40, [int]$Workers = 56, [string]$Approve = "5313727b")

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$log = Join-Path $root "runs\watchdog.log"
$py = Join-Path $root ".venv\Scripts\python.exe"
$lastRestart = Get-Date

function Write-Log($m) {
    # a reader may hold the file briefly: retry instead of losing the line
    for ($k = 0; $k -lt 10; $k++) {
        try { [IO.File]::AppendAllText($log, "$(Get-Date -Format s) $m`r`n"); return } catch { Start-Sleep -Milliseconds 500 }
    }
}

function Get-Rate {
    $out = "" | & $py (Join-Path $root "scripts\label_rate.py") 2>$null  # stdin closed: never waits
    if (-not $out) { return @(-1, -1) }
    $p = "$out".Trim().Split(" ")
    return @([int]$p[0], [int]$p[1])
}

function Get-Job { @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'labels --approve' }) }

function Restart-Labels($why) {
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'labels --approve' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 3
    $cmd = "cmd.exe /c cd /d `"$root`" && .venv\Scripts\pythonw.exe -m certcascade.cli.main labels --approve $Approve --workers $Workers --detached >> runs\full_labels.log 2>> runs\full_labels.err"
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $cmd; CurrentDirectory = $root}
    Set-Content -Path (Join-Path $root "runs\full_labels.pids") -Value $r.ProcessId -Encoding ascii
    $script:lastRestart = Get-Date
    Write-Log "RESTART ($why) -> pid $($r.ProcessId)"
}

# Single instance: Task Scheduler re-launches this every 10 min (D-086); a second copy exits.
$others = @(Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and $_.Name -eq 'powershell.exe' -and $_.CommandLine -match 'label_watchdog' })
if ($others.Count -gt 0) { exit 0 }
# Done only when every label exists. (The log keeps old runs: a "run ... done=" summary line
# also appears when a run stops early, e.g. its provider circuit opened. 2026-10-06.)
$rate0, $total0 = Get-Rate
if ($total0 -ge 12020) { exit 0 }

Write-Log "watchdog started (min $MinPer10 per 10 min, workers $Workers)"
if ((Get-Job).Count -eq 0) { Restart-Labels "start: no job running" }
while ($true) {
    Start-Sleep -Seconds 300
    $rate, $total = Get-Rate
    $alive = (Get-Job).Count -gt 0
    $since = ((Get-Date) - $lastRestart).TotalMinutes
    Write-Log "check: total $total, last 10 min $rate, alive $alive"
    if ($total -ge 12020) { Write-Log "all labels done; watchdog exits"; break }
    if (-not $alive) {  # died or stopped early (circuit open): cool down 10 min, then resume
        if ($since -ge 10) { Restart-Labels "job not running" } else { Write-Log "job not running; cooling down" }
        continue
    }
    if ($rate -ge 0 -and $rate -lt $MinPer10 -and $since -ge 15) { Restart-Labels "slow: $rate in 10 min" }
}
