param(
    [switch]$UseVenv = $true
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

$Python = if ($UseVenv -and (Test-Path ".\.venv\Scripts\python.exe")) {
    ".\.venv\Scripts\python.exe"
} else {
    "python"
}

& $Python -m aurex.runtime.app
