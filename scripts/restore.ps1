param(
    [Parameter(Mandatory = $true)]
    [string]$Archive,
    [switch]$WhatIfOnly
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$ArchivePath = Resolve-Path $Archive
$Staging = Join-Path ([System.IO.Path]::GetTempPath()) "aurex-restore-$([Guid]::NewGuid())"
New-Item -ItemType Directory -Force -Path $Staging | Out-Null

try {
    Expand-Archive -LiteralPath $ArchivePath -DestinationPath $Staging -Force
    foreach ($Relative in @("config", "data\database", "data\paper")) {
        $Candidate = Join-Path $Staging $Relative
        if (Test-Path $Candidate) {
            Write-Host "Validated restore payload: $Relative"
            if (-not $WhatIfOnly) {
                Copy-Item -LiteralPath $Candidate -Destination (Join-Path $Root $Relative) -Recurse -Force
            }
        }
    }
    Write-Host "Restore validation completed."
} finally {
    Remove-Item -LiteralPath $Staging -Recurse -Force -ErrorAction SilentlyContinue
}
