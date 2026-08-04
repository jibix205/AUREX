param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

Write-Host "AUREX environment validation"
& $Python --version
& $Python -m compileall -q src
& $Python -m pytest -q

$Profile = Join-Path $Root "config\runtime_profile.json"
if (Test-Path $Profile) {
    Write-Host "Runtime profile present: $Profile"
} else {
    Write-Host "Runtime profile missing: $Profile"
}

Write-Host "Validation complete. Real MT5, Telegram, broker, demo, and live checks require target deployment credentials."
