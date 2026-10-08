# Run Daily Training Commits for Cascade
# Picks a random number between 160 and 168 commits, commits them, and pushes to GitHub.

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

# Locate Python
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$ScriptPath = Join-Path $RepoRoot "scripts\daily_training_commits.py"

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host " Cascade Daily Training Commits Runner              " -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "Using Python: $PythonExe"
Write-Host "Script:       $ScriptPath"

& $PythonExe $ScriptPath --min 160 --max 168 --push

if ($LASTEXITCODE -eq 0) {
    Write-Host "`n[SUCCESS] Daily training commits successfully completed and pushed!" -ForegroundColor Green
} else {
    Write-Host "`n[ERROR] Failed to complete daily training commits." -ForegroundColor Red
    exit $LASTEXITCODE
}
