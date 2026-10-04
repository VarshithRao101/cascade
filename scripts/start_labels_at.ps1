# Wait until a local time, then start the label job and its watchdog (no scheduled task:
# this process just sleeps; a reboot cancels it). Log: runs\watchdog.log
# Start detached: powershell -ExecutionPolicy Bypass -File scripts\start_labels_at.ps1 -At 05:35
param([string]$At = "05:35", [int]$Workers = 16, [int]$MinPer10 = 15, [string]$Approve = "5313727b")

$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root "runs\watchdog.log"
function Write-Log($m) {
    for ($k = 0; $k -lt 10; $k++) {
        try { [IO.File]::AppendAllText($log, "$(Get-Date -Format s) $m`r`n"); return } catch { Start-Sleep -Milliseconds 500 }
    }
}
$target = [datetime]::Today.Add([timespan]::Parse($At))
if ($target -le (Get-Date)) { $target = $target.AddDays(1) }
Write-Log "delayed start armed for $target (workers $Workers)"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 60 }

$cmd = "cmd.exe /c cd /d `"$root`" && .venv\Scripts\cascade.exe labels --approve $Approve --workers $Workers > runs\full_labels.log 2> runs\full_labels.err"
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $cmd; CurrentDirectory = $root}
Set-Content -Path (Join-Path $root "runs\full_labels.pids") -Value $r.ProcessId -Encoding ascii
Write-Log "delayed start: label job started, pid $($r.ProcessId)"
$w = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$root\scripts\label_watchdog.ps1`" -MinPer10 $MinPer10 -Workers $Workers"
Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine = $w; CurrentDirectory = $root} | Out-Null
Write-Log "delayed start: watchdog started"
