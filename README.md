# AUREX AI Trading System

AUREX is a dependency-injected AI trading runtime for a Windows VPS, MetaTrader 5, and Telegram operation. The current implementation is readiness-gated for paper trading: strategy plugins produce proposals, and all proposals must pass coordinator, news, adaptive, AI, risk, execution policy, and universal execution boundaries.

## AUREX Intelligence Core

AIC adds MT5-backed multi-timeframe chart capture, local OpenCV/NumPy/Pillow vision, institutional
analysis, permanent trade learning, pattern statistics, searchable memory, 0-100 confidence,
trade replay, five-period reporting, Telegram intelligence panels, and daily evidence-based review.
It is observational and cannot bypass strategy, AI, risk, execution, or broker authorization.

See [AIC Architecture](docs/aic/ARCHITECTURE.md) and [AIC User Guide](docs/aic/USER_GUIDE.md).

## Telegram Assistant

Telegram uses one persistent editable control center plus a deterministic local conversational
router. It queries MT5, runtime, AIC, risk, memory, patterns, replay, and reports without an external
AI service. See [Telegram Assistant](docs/TELEGRAM_ASSISTANT.md).

## Current Status

- Deterministic unit/integration tests pass locally.
- Paper execution uses `PaperExecutionAdapter` and must not call `BrokerAdapter.place_order()`.
- Runtime registration falls back to monitoring mode when profile, account-risk, symbols, or plugins are not ready.
- Windows, Telegram, MT5 terminal, broker, and demo-account integration have been validated on the target host. Live-money execution remains intentionally unvalidated.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,mt5]"
python -m compileall -q src
pytest -q
```

Use `python -m pip install -e ".[dev]"` only for test-only development where the MT5 runtime will not be started. `python -m aurex.runtime.app` requires the `mt5` extra because it imports the official `MetaTrader5` Python package.

## Runtime

```powershell
python -m aurex.runtime.app
```

The runtime must start in monitoring/readiness-gated mode unless all readiness checks pass. Do not place credentials in JSON, SQLite, logs, EventBus payloads, Telegram messages, source code, or tests.
