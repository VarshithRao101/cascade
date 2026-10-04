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

function Write-Log($m) { "$(Get-Date -Format s) $m" | Add-Content -Path $log -Encoding utf8 }

function Get-Rate {
    $code = "import sqlite3; c=sqlite3.connect('runs/cascade.db'); " +
            "print(c.execute(""select count(*) from labels where ts > strftime('%Y-%m-%dT%H:%M:%S','now','-10 minutes')"").fetchone()[0], " +
            "c.execute(""select count(*) from labels where executor_id like 't%'"").fetchone()[0])"
    $out = & $py -c $code 2>$null
    if (-not $out) { return @(-1, -1) }
    $p = "$out".Trim().Split(" ")
    return @([int]$p[0], [int]$p[1])
}

function Get-Job { @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'cascade.exe' -and $_.CommandLine -match 'labels --approve' }) }

function Restart-Labels($why) {
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'labels --approve' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 3
    $cmd = "cmd.exe /c cd /d `"$root`" && .venv\Scripts\cascade.exe labels --approve $Approve --workers $Workers > runs\full_labels.log 2> runs\full_labels.err"
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $cmd; CurrentDirectory = $root}
    Set-Content -Path (Join-Path $root "runs\full_labels.pids") -Value $r.ProcessId -Encoding ascii
    $script:lastRestart = Get-Date
    Write-Log "RESTART ($why) -> pid $($r.ProcessId)"
}

Write-Log "watchdog started (min $MinPer10 per 10 min, workers $Workers)"
while ($true) {
    Start-Sleep -Seconds 300
    if (Select-String -Path (Join-Path $root "runs\full_labels.log") -Pattern '^run ' -Quiet -ErrorAction SilentlyContinue) {
        Write-Log "label run finished; watchdog exits"; break
    }
    $rate, $total = Get-Rate
    $alive = (Get-Job).Count -gt 0
    $since = ((Get-Date) - $lastRestart).TotalMinutes
    Write-Log "check: total $total, last 10 min $rate, alive $alive"
    if ($total -ge 12020) { Write-Log "all labels done; watchdog exits"; break }
    if (-not $alive) { Restart-Labels "job not running" ; continue }
    if ($rate -ge 0 -and $rate -lt $MinPer10 -and $since -ge 15) { Restart-Labels "slow: $rate in 10 min" }
}
