# MT5 SETUP

1. Install MetaTrader 5 on the Windows VPS.
2. Log in to a broker demo account in the terminal.
3. When more than one MT5 terminal is installed, set the exact executable in `.env`:

```text
AUREX_MT5_TERMINAL_PATH=C:\Program Files\MetaTrader 7\terminal64.exe
```

Also set `account_id`, `broker`, and `server` in `config/runtime_profile.json` to explicit values. Do not use the `CURRENT_MT5_*` sentinels on a multi-terminal host.
4. Enable algorithmic trading where required by the broker/terminal.
5. Confirm the terminal exposes the symbols configured in `RuntimeProfileConfiguration`.
6. Install AUREX with MT5 support:

```powershell
python -m pip install -e ".[dev,mt5]"
```

7. Start AUREX and verify that `Account ID matches broker login` passes before allowing the trading pipeline to run.

The two installed terminals on this host were mapped and the AUREX demo runtime was validated against the explicitly configured terminal and account.
