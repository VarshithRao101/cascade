# Starts the auto-sync watcher in the background (hidden window).
# Stop it with:  Get-Process pythonw | Where-Object { $_.CommandLine -like '*autosync*' } | Stop-Process
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $py)) { $py = "pythonw" }
Start-Process -FilePath $py -ArgumentList "`"$root\scripts\autosync.py`"" -WorkingDirectory $root -WindowStyle Hidden
Write-Output "autosync started; log: $root\.autosync.log"
