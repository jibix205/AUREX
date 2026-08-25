# AUREX TradingView adapter

This bridge delegates symbol search and chart history to the user-supplied
`jibix205/TradingView-API` package. It is research-only and has no MT5 or
order-routing imports. Install its local dependency once with:

```powershell
npm install --prefix tools/tradingview_adapter
```

Anonymous public-feed access is attempted when no session is configured. An
existing TradingView session token/signature may be supplied only through the
gitignored `.env` file:

```text
AUREX_TRADINGVIEW_SESSION_TOKEN=...
AUREX_TRADINGVIEW_SESSION_SIGNATURE=...
```

Do not use a password, cookie-extraction script, or login automation. Feed
entitlement and server history limits are reported by AUREX; missing bars are
never fabricated.
