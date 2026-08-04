param(
    [string]$ProcessName = "python"
)

$ErrorActionPreference = "Stop"
$Matches = Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -like "$ProcessName*" -and
        $_.CommandLine -match "aurex\.runtime\.app"
    }

foreach ($Process in $Matches) {
    Stop-Process -Id $Process.ProcessId -Force
    Write-Host "Stopped AUREX runtime process $($Process.ProcessId)."
}

if (-not $Matches) {
    Write-Host "No AUREX runtime process found."
}
