# INSTALL

## Windows PowerShell

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\install.ps1
```

The installer creates `.venv`, installs AUREX in editable mode with development plus MT5 runtime dependencies, compiles `src`, and runs `pytest -q`.

For manual setup before running `python -m aurex.runtime.app`, install:

```powershell
python -m pip install -e ".[dev,mt5]"
```

The shorter `.[dev]` install is test-only and will not install the official `MetaTrader5` package.

## Secrets

Store deployment credentials only through the SecretProvider/Windows DPAPI flow. Do not write Telegram tokens, MT5 passwords, account numbers, broker credentials, or chat IDs into config files.
