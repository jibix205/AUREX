param(
    [string]$ServiceName = "AUREXPaperRuntime",
    [string]$NssmPath = "nssm.exe"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$RunScript = Join-Path $Root "scripts\run_runtime.ps1"

& $NssmPath install $ServiceName "powershell.exe" "-NoProfile -ExecutionPolicy Bypass -File `"$RunScript`""
& $NssmPath set $ServiceName AppDirectory $Root
& $NssmPath set $ServiceName Start SERVICE_DEMAND_START
& $NssmPath set $ServiceName AppStopMethodConsole 15000

Write-Host "NSSM service '$ServiceName' configured for manual start."
