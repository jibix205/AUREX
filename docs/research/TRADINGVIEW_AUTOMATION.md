# TradingView research automation

AUREX uses the user-supplied `jibix205/TradingView-API` repository through the
local Node adapter in `tools/tradingview_adapter`. AUREX does not implement a
second TradingView protocol, perform password login, extract cookies, scrape a
browser, bypass CAPTCHA, or connect the adapter to MT5 execution.

The package exposes public symbol search, chart OHLC periods, date-pointed
history, replay, and realtime updates. AUREX requests bounded history chunks
(up to 5,000 bars) and walks the package's `to` timestamp backward. Actual
history depth, symbols, timeframes, feed entitlement, and server limits are
TradingView-dependent; unavailable or partial ranges are reported and missing
bars are never fabricated.

## Installation

From the AUREX root, install the repository package once:

```powershell
npm install --prefix tools/tradingview_adapter
```

Node.js 14 or newer is required. If Node or the dependency is absent, Telegram
and runtime status report the connector as unavailable while CSV fallback stays
usable.

## Secure configuration

Anonymous public-feed access is attempted by default. If an existing authorized
TradingView session is needed, configure only the session values in the
gitignored `.env` file:

```text
AUREX_TRADINGVIEW_SESSION_TOKEN=...
AUREX_TRADINGVIEW_SESSION_SIGNATURE=...
AUREX_TRADINGVIEW_SYMBOL_MAP=XAUUSD=FOREXCOM:XAUUSD,BTCUSD=BINANCE:BTCUSDT,EURUSD=FX:EURUSD
```

Do not use a TradingView password or put session values in source, reports,
Telegram, or logs. The runtime only exposes whether a session is configured.

## Commands

The authorized Telegram admin chat can use:

```text
/tv
/tv_status
/tv_test
/tv_symbols XAUUSD
/tv_sync XAUUSD 15m 2020-01-01 2026-08-25
/tv_dataset XAUUSD 15m
/tv_sync_all
```

Datasets are stored in research-only SQLite tables with source, provider,
canonical symbol, timeframe, version, quality, correction records, and sync
timestamps. TradingView CSV import remains available as a fallback when the
feed cannot provide a requested range.

This subsystem has no call path to live MT5 execution. It feeds replay,
backtesting, AIC, and paper validation only.
