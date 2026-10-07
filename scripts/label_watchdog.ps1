# Label-run watchdog: restarts `cascade labels` when it died or got too slow.
# Checks every 5 min; restart if < $MinPer10 labels in the last 10 min (or no job running);
# at most one restart per 15 min per lane; exits when every label exists.
# D-091: two lanes run side by side (t2a alone; t1a,t1b,t3a), so a provider outage on one
# model no longer stalls the others. Each lane has its own approval code (its dry-run plan).
# Start detached:  powershell -ExecutionPolicy Bypass -File scripts\label_watchdog.ps1
param([int]$MinPer10 = 40, [int]$Workers = 56, [string]$Approve = "5313727b")

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$log = Join-Path $root "runs\watchdog.log"
$py = Join-Path $root ".venv\Scripts\python.exe"
$lanes = @(
    @{ Name = "t2a";  Ex = "t2a";         Code = "9e1bc9ad"; Last = Get-Date },
    @{ Name = "rest"; Ex = "t1a,t1b,t3a"; Code = "38d84e6e"; Last = Get-Date }
)

function Write-Log($m) {
    # a reader may hold the file briefly: retry instead of losing the line
    for ($k = 0; $k -lt 10; $k++) {
        try { [IO.File]::AppendAllText($log, "$(Get-Date -Format s) $m`r`n"); return } catch { Start-Sleep -Milliseconds 500 }
    }
}

function Get-Rate($ex = "") {
    $out = "" | & $py (Join-Path $root "scripts\label_rate.py") $ex 2>$null  # stdin closed: never waits
    if (-not $out) { return @(-1, -1) }
    $p = "$out".Trim().Split(" ")
    return @([int]$p[0], [int]$p[1])
}

function Get-Job($pat = 'labels --approve') { @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match $pat }) }

function Restart-Lane($lane, $why) {
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "labels --approve $($lane.Code)" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 3
    $cmd = "cmd.exe /c cd /d `"$root`" && .venv\Scripts\pythonw.exe -m certcascade.cli.main labels --approve $($lane.Code) --executors $($lane.Ex) --workers $Workers --detached >> runs\labels_$($lane.Name).log 2>> runs\labels_$($lane.Name).err"
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $cmd; CurrentDirectory = $root}
    $lane.Last = Get-Date
    Write-Log "RESTART $($lane.Name) ($why) -> pid $($r.ProcessId)"
}

# Single instance: Task Scheduler re-launches this every 10 min (D-086); a second copy exits.
$others = @(Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and $_.Name -eq 'powershell.exe' -and $_.CommandLine -match 'label_watchdog' })
if ($others.Count -gt 0) { exit 0 }
# Done only when every label exists. (The log keeps old runs: a "run ... done=" summary line
# also appears when a run stops early, e.g. its provider circuit opened. 2026-10-06.)
$rate0, $total0 = Get-Rate
if ($total0 -ge 12020) { exit 0 }

Write-Log "watchdog started (lanes: t2a | t1a,t1b,t3a; min $MinPer10 per 10 min, workers $Workers each)"
# the old single all-executor job (code $Approve) is replaced by the lanes
Get-Job "labels --approve $Approve" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
foreach ($lane in $lanes) { if ((Get-Job "labels --approve $($lane.Code)").Count -eq 0) { Restart-Lane $lane "start: no job running" } }
while ($true) {
    Start-Sleep -Seconds 300
    foreach ($lane in $lanes) {
        $rate, $total = Get-Rate $lane.Ex
        $alive = (Get-Job "labels --approve $($lane.Code)").Count -gt 0
        $since = ((Get-Date) - $lane.Last).TotalMinutes
        Write-Log "check $($lane.Name): total $total, last 10 min $rate, alive $alive"
        if ($total -ge 12020) { Write-Log "all labels done; watchdog exits"; exit 0 }
        if (-not $alive) {  # died or stopped early (circuit open): cool down 10 min, then resume
            if ($since -ge 10) { Restart-Lane $lane "job not running" } else { Write-Log "$($lane.Name) not running; cooling down" }
            continue
        }
        if ($rate -ge 0 -and $rate -lt $MinPer10 -and $since -ge 15) { Restart-Lane $lane "slow: $rate in 10 min" }
    }
}
