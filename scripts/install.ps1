param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

& $Python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -e ".[dev,mt5]"
& ".\.venv\Scripts\python.exe" -m compileall -q src
& ".\.venv\Scripts\pytest.exe" -q

Write-Host "AUREX install completed. Configure deployment secrets through SecretProvider/DPAPI, not files."
