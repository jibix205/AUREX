param(
    [string]$Destination = "backups"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$BackupRoot = Join-Path $Root $Destination
$Out = Join-Path $BackupRoot "aurex-backup-$Timestamp"
New-Item -ItemType Directory -Force -Path $Out | Out-Null

foreach ($Relative in @("config", "data\paper")) {
    $Source = Join-Path $Root $Relative
    if (Test-Path $Source) {
        Copy-Item -LiteralPath $Source -Destination (Join-Path $Out $Relative) -Recurse -Force
    }
}

$Database = Join-Path $Root "data\database\aurex.db"
if (Test-Path $Database) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Out "data\database") | Out-Null
    Copy-Item -LiteralPath $Database -Destination (Join-Path $Out "data\database\aurex.db") -Force
}

Compress-Archive -LiteralPath (Join-Path $Out "*") -DestinationPath "$Out.zip" -Force
Remove-Item -LiteralPath $Out -Recurse -Force
Write-Host "Backup written to $Out.zip"
