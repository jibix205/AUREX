# FAQ

## What is AUREX?

AUREX is a readiness-gated trading runtime for MetaTrader 5. Strategy plugins create trade proposals, then coordinator, news, adaptive, AI, risk, execution policy, broker adapter, and MT5 gateway layers decide what happens next.

## Demo vs Live

Demo mode is for broker-demo validation. Live mode requires all demo readiness checks plus explicit operator confirmation and a live risk warning acceptance.

## How Strategies Work

Strategies cannot place trades. They only return normalized proposals.

## How AI Scores

The AI decision engine scores supplied public context. It does not fetch broker data and does not execute.

## How Risk Protects

The InstitutionalRiskEngine is the final approval authority before execution.

## Why Monitoring Mode Is Active

Monitoring mode is active when readiness fails, trading is not configured, symbols/plugins are missing, MT5 is unavailable, or account-risk state is unavailable.

## How Credentials Are Stored

Deployment secrets must be stored through SecretProvider/Windows DPAPI. Do not store secrets in JSON, SQLite, logs, EventBus payloads, Telegram messages, tests, source code, or deployment ZIPs.

## How To Enable Strategies Or Symbols

Use Telegram operator controls or edit the non-secret runtime profile. Strategy plugins and symbols still need readiness validation before trading starts.

## How To Pause, Stop, Or Restart

Use Telegram runtime controls or the Windows scripts in `scripts/`.

## How To Rotate A Token

Rotate it with BotFather, update SecretProvider/DPAPI storage, and restart AUREX. Treat any token pasted publicly as compromised.
