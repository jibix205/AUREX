param(
    [string]$Python = "python",
    [switch]$Mt5Preflight
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

Write-Host "AUREX environment validation"
Write-Host ("Python: {0}" -f (& $Python --version))
& $Python -m compileall -q src
& $Python -m pytest -q

$MetaTrader = Get-Process -Name "terminal64" -ErrorAction SilentlyContinue
if ($null -ne $MetaTrader) {
    Write-Host "MT5 process: PASS (terminal64.exe running)"
} else {
    Write-Host "MT5 process: BLOCKED (terminal64.exe is not running)"
}

$Profile = Join-Path $Root "config\runtime_profile.json"
if (Test-Path $Profile) {
    $ProfileData = Get-Content -Raw $Profile | ConvertFrom-Json
    Write-Host "Configuration: PASS"
    Write-Host ("Runtime mode: {0}" -f $ProfileData.runtime_mode.ToUpperInvariant())
    $Account = [string]$ProfileData.account_id
    $Suffix = $Account.Substring([Math]::Max(0, $Account.Length - 4))
    Write-Host ("Account identity: configured (******{0})" -f $Suffix)
    Write-Host ("Broker/server: {0} / {1}" -f $ProfileData.broker, $ProfileData.server)
    Write-Host ("Symbols: {0}" -f ($ProfileData.enabled_symbols -join ", "))
} else {
    Write-Host "Configuration: BLOCKED (runtime profile missing)"
}

if ($Mt5Preflight) {
    Write-Host "Running safe MT5 preflight (read-only; no credentials or orders)..."
    $Code = @'
import os
import MetaTrader5 as mt5
path = os.getenv("AUREX_MT5_TERMINAL_PATH")
ok = mt5.initialize(path=path, timeout=120000) if path else mt5.initialize(timeout=120000)
print("MT5 IPC: PASS" if ok else "MT5 IPC: BLOCKED {0}".format(mt5.last_error()))
if ok:
    terminal = mt5.terminal_info()
    account = mt5.account_info()
    print("Broker/server: {0} / {1}".format(getattr(account, "company", "unknown"), getattr(account, "server", "unknown")))
    login = str(getattr(account, "login", "unknown"))
    print("Account: ******{0}".format(login[-4:]))
    print("Permissions: account={0} expert={1} terminal={2} terminal_expert={3}".format(getattr(account, "trade_allowed", None), getattr(account, "trade_expert", None), getattr(terminal, "trade_allowed", None), not getattr(terminal, "tradeapi_disabled", True)))
    mt5.shutdown()
'@
    & $Python -c $Code
}

Write-Host "Validation complete. MT5 preflight is read-only and never submits orders."
