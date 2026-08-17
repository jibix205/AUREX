# AUREX AI Trading System

AUREX is a dependency-injected algorithmic trading runtime for Python 3.12, Windows,
MetaTrader 5 (MT5), Telegram, and Google Gemini. It discovers the connected broker account,
normalizes market data, evaluates independent strategy plugins, applies deterministic AI and
institutional risk gates, submits only approved orders through a broker-neutral execution layer,
and records operational evidence for reporting, replay, memory, and review.

This document is the primary engineering and operational handoff. A developer or coding agent
should read it before changing or starting AUREX on a new machine.

> **Risk notice:** AUREX does not guarantee entries, profitability, or protection from loss.
> Strategies and AI produce analysis; the risk engine remains authoritative. Paper and demo
> validation should precede live use. The operator is responsible for broker permissions,
> account funding, configuration, monitoring, and every live-mode acceptance.

## Table of Contents

1. [What AUREX Is](#what-aurex-is)
2. [Current Implementation](#current-implementation)
3. [System Architecture](#system-architecture)
4. [Trading Pipeline](#trading-pipeline)
5. [Strategy Catalog](#strategy-catalog)
6. [Risk, Execution, and Loss Protection](#risk-execution-and-loss-protection)
7. [AUREX Intelligence Core](#aurex-intelligence-core)
8. [Gemini Intelligence Layer](#gemini-intelligence-layer)
9. [Telegram Operator Control Center](#telegram-operator-control-center)
10. [MT5 and Broker Integration](#mt5-and-broker-integration)
11. [Configuration](#configuration)
12. [Fresh-Machine Installation](#fresh-machine-installation)
13. [Starting and Stopping AUREX](#starting-and-stopping-aurex)
14. [Build, Test, and Release](#build-test-and-release)
15. [Persistence, Backup, and Migration](#persistence-backup-and-migration)
16. [Operations and Diagnostics](#operations-and-diagnostics)
17. [Repository Map](#repository-map)
18. [Engineering Rules](#engineering-rules)
19. [Handoff Checklist](#handoff-checklist)

## What AUREX Is

AUREX is an event-driven trading operating system, not one indicator or one Expert Advisor.
Its responsibilities are separated deliberately:

- MT5 supplies the account, broker capabilities, symbols, ticks, candles, positions, orders,
  and deal history.
- Market services validate and cache normalized ticks and completed candles.
- Structure services derive swings, trend, BOS, CHoCH, liquidity, order blocks, fair value gaps,
  ranges, volatility, and session context.
- Strategy plugins inspect normalized context and emit `TradeProposal` objects. They cannot call
  MT5 or place orders.
- The strategy coordinator ranks proposals and keeps each strategy's proposal independently
  attributable.
- News, adaptive, deterministic AI, and risk gates can reject a proposal.
- The universal execution engine is the only trading layer allowed to reach the broker adapter.
- The AUREX Intelligence Core (AIC) captures charts, learns from completed trades, builds
  reports, stores memory, and supports replay and pattern statistics.
- Telegram provides an authenticated conversational control plane.
- Gemini is an optional provider-neutral intelligence and language-translation layer. It never
  receives direct broker authority.

The primary production entry point is:

```powershell
python -m aurex.runtime.app
```

## Current Implementation

The source tree contains a complete runnable composition for one configured MT5 account and an
authenticated Telegram operator. It supports `paper`, `demo`, and `live` runtime modes.

Implemented capabilities include:

- Explicit MT5 terminal-path binding for machines with multiple terminals.
- Broker/account/server readiness validation before pipeline registration.
- Canonical-to-broker symbol mapping and broker capability discovery.
- M1, M5, M15, M30, H1, H4, and D1 market/chart support.
- Fourteen packaged strategy plugins; the demo opportunity plugin is demo-only, so a live
  profile normally loads thirteen.
- Independent strategy attribution through proposal, AI, risk, execution, trade memory, and
  reporting.
- A persistent per-strategy loss circuit breaker: three consecutive closed losses pause only
  that strategy for thirty minutes by default.
- Account-scoped deterministic risk sizing and portfolio/exposure limits.
- Paper, demo, and live execution policies with live operator acceptance.
- Telegram dashboard, natural-language intent routing, confirmations, charts, reports,
  notifications, account/risk/strategy controls, price alerts, and manual order requests.
- Gemini text, image, and constrained control-directive translation through the official
  `google-genai` SDK.
- Retrieval-first AIC memory, validated knowledge reuse, bounded caching, confidence levels,
  multimodal chart analysis, and structured learning without model retraining.
- SQLite event audit and knowledge projections, AIC artifacts, JSONL logs, backup/recovery
  scripts, and a broad deterministic test suite.

Private deployment state is intentionally not committed. The following must be recreated or
restored on a new host: `.env`, `config/runtime_profile.json`, the SQLite database, Telegram
operator state, AIC artifacts, and logs.

## System Architecture

```text
Telegram operator / scheduler / runtime
                 |
                 v
       Dependency-injected composition root
                 |
       +---------+--------------------+
       |                              |
       v                              v
MT5 broker gateway             Intelligence event bus
       |                              |
       v                              +--> SQLite event audit / knowledge
Market data adapter                  +--> Telegram notifications
       |                              +--> AIC memory / reports / replay
       v
Validated tick and candle cache
       |
       v
Structure + market context + sessions + news
       |
       v
Independent strategy plugins
       |
       v
Coordinator -> news -> adaptive -> deterministic AI -> risk
       |
       v
Runtime execution policy (paper / demo / live)
       |
       v
Universal execution engine -> broker adapter -> MT5
```

### Architectural boundaries

| Component | May do | Must not do |
|---|---|---|
| Strategy plugin | Read normalized context and emit proposals | Call MT5, size final risk, or place orders |
| Gemini/AIC | Analyze evidence, explain, retrieve memory, translate requests | Override permissions, risk, or call the broker directly |
| Deterministic AI | Score and accept/reject a proposal | Approve portfolio risk or execute |
| Risk engine | Size, validate, and approve/reject | Submit broker orders |
| Telegram | Call allow-listed application services after authorization/confirmation | Bypass execution policy or risk |
| Execution engine | Execute an approved normalized request | Invent a strategy signal or bypass readiness |
| Broker adapter | Translate normalized operations to MT5 | Own strategy or risk decisions |
| Analytics/learning | Read historical evidence and create projections | Mutate live trading decisions automatically |

Synchronous calls are used when a decision is required immediately, such as risk approval before
execution. Significant outcomes are also published as immutable domain events for audit,
notifications, memory, analytics, and recovery.

## Trading Pipeline

`src/aurex/runtime/trading_pipeline.py` is the active pipeline composition.

```text
1. Refresh per-strategy loss-pause state from completed AIC trades
2. Evaluate every enabled, non-paused strategy independently
3. Collect TradeProposal objects and isolate individual plugin failures
4. Coordinate/rank proposals and resolve same-symbol directional conflicts
5. Apply news filtering
6. Apply adaptive proposal limits/scoring
7. Enforce per-strategy/symbol/direction execution and rejection cooldowns
8. Run deterministic AI scoring
9. Build a fresh account/risk request from current MT5 state
10. Run the institutional risk engine
11. Execute through the mode-specific execution adapter
12. Publish execution events and retain strategy attribution
```

Pipeline order is not optional. A proposal cannot jump from a strategy or Gemini directly to MT5.

### Proposal independence

The duplicate key includes strategy ID, symbol, direction, entry, stop loss, and take profit.
Therefore two strategies can propose the same market setup without being merged into one anonymous
trade. Accepted proposals are executed independently and retain their strategy IDs in execution
events and AIC trade records. Same-symbol quantity is still bounded by the configured risk policy,
and contradictory directions are resolved by the coordinator rather than blindly hedged.

### Cooldowns

The runtime currently applies these in-memory cooldowns per `(strategy, symbol, direction)`:

| Cooldown | Default | Purpose |
|---|---:|---|
| Successful execution | 15 minutes | Prevent repeated entries from the same setup loop |
| Risk/execution rejection | 2 minutes | Prevent repeated broker/risk spam |
| Consecutive-loss pause | Profile setting, normally 30 minutes | Temporarily stop only the losing strategy |

Execution and rejection cooldowns reset when the process restarts. The consecutive-loss pause is
persisted in the knowledge database and survives restart.

## Strategy Catalog

Strategies are discovered through the `aurex.strategies` Python entry-point group in
`pyproject.toml`.

| Plugin ID | Market/timeframe | Purpose | Modes |
|---|---|---|---|
| `ema_pullback_scalper` | Gold/BTC M1 | M1 continuation after EMA pullback, aligned with M5 structure and M15 bias | Paper, demo, live |
| `gold_trend` | Gold M1 | Multi-timeframe gold trend continuation during London/New York sessions | Paper, demo, live |
| `btc_momentum` | BTC M1 | Continuous-market, multi-timeframe BTC momentum continuation | Paper, demo, live |
| `ema_trend_continuation` | Gold/BTC M5 | EMA20 pullback continuation | Paper, demo, live |
| `bos_market_structure` | Gold/BTC M5 | Continuation after confirmed M15 break of structure | Paper, demo, live |
| `choch_continuation` | Gold/BTC M5 | Continuation after M15 change of character | Paper, demo, live |
| `liquidity_sweep` | Gold/BTC M5 | Reversal after equal-level liquidity sweep and confirmation | Paper, demo, live |
| `order_block` | Gold/BTC M5 | Institutional order-block mitigation continuation | Paper, demo, live |
| `fair_value_gap` | Gold/BTC M5 | Imbalance/FVG mitigation continuation | Paper, demo, live |
| `london_session_momentum` | Gold/BTC M5 | London-session directional impulse continuation | Paper, demo, live |
| `new_york_session_momentum` | Gold/BTC M5 | New York-session directional impulse continuation | Paper, demo, live |
| `volatility_breakout` | Gold/BTC M1 | Volatility expansion breakout with higher-timeframe alignment | Paper, demo, live |
| `range_reversal` | Gold/BTC M1 | Range-boundary sweep and rejection reversal | Paper, demo, live |
| `demo_opportunity_momentum` | Gold/BTC M1 | Conservative demo execution-path validation | Demo only |

The packaged canonical symbols are currently `XAUUSDC` and `BTCUSDC`. Broker symbols such as
`XAUUSD`, `XAUUSDm`, `XAUUSDc`, `BTCUSD`, or `BTCUSDm` are mapped in the runtime profile.

### Strategy loss circuit breaker

`StrategyLossCircuitBreaker` consumes completed `aic_trade` knowledge records in chronological
order and maintains account-scoped state:

- A losing outcome or negative profit increments that strategy's consecutive-loss count.
- A non-losing close resets the count.
- Reaching `strategy_loss_limit` pauses only that strategy.
- `strategy_pause_minutes` controls automatic resume time.
- Other strategies continue evaluating and trading.
- Process restart reloads the pause state and already-processed trade IDs.
- Telegram's Strategies page displays the rule and currently paused strategies.

Defaults are three losses and thirty minutes. Change them only in the private runtime profile and
validate the behavior in paper/demo mode.

## Risk, Execution, and Loss Protection

The risk engine receives normalized broker specifications, current account state, existing
positions, an AI-approved proposal, and an immutable `RiskPolicy`. It is the final authority before
execution.

Important policy fields include:

| Field | Meaning |
|---|---|
| `sizing_mode` | `fixed_lot`, fixed money, percentage, or supported Kelly-based sizing |
| `fixed_lot` | Requested lot when fixed-lot sizing is selected |
| `fixed_risk_money` | Money risk used by fixed-money sizing |
| `risk_per_trade_percent` | Maximum risk for one proposal |
| `max_daily_risk_percent` | Daily aggregate risk ceiling |
| `max_weekly_loss_percent` | Weekly loss protection |
| `max_monthly_loss_percent` | Monthly loss protection |
| `max_drawdown_percent` | Peak-equity drawdown protection |
| `max_floating_drawdown_percent` | Open-position drawdown protection |
| `max_positions` | Portfolio-wide position cap |
| `max_positions_per_symbol` | Same-symbol cap |
| `max_positions_per_asset_class` | Asset-class cap |
| `max_correlation_exposure_percent` | Correlated exposure ceiling |
| `max_leverage_utilization_percent` | Margin/equity utilization ceiling |
| `min_free_margin` | Free-margin floor |
| `max_spread` | Optional spread ceiling |
| `require_healthy_market` | Requires current healthy market data |
| `require_open_session` | Requires broker/session availability |
| `require_news_allowed` | Requires news filter approval |
| `require_schedule_allowed` | Requires configured trading schedule approval |

The broker's minimum volume is not automatically safe for a small balance. Stop distance, tick
value, contract size, margin, and configured risk can make even the minimum lot invalid. AUREX
reports requested risk, allowed risk, and a broker-normalized safe lot for confirmed manual-order
rejections when enough symbol data is available.

### Runtime modes

| Mode | Execution behavior |
|---|---|
| `paper` | Uses `PaperExecutionAdapter`; no broker order is submitted |
| `demo` | Uses MT5 only when the discovered account is demo/contest and profile/account validation passes |
| `live` | Uses MT5 only when readiness passes and the authorized Telegram operator has accepted live execution for the current account |

Changing the mode does not weaken the risk engine. Live acceptance is account-specific and should
be repeated after changing accounts.

### Manual Telegram orders

A manual order request is still an AUREX proposal. The local system obtains a current quote and
candles, prepares entry/SL/TP evidence, shows a review card, requires confirmation, then sends the
request through deterministic AI, risk, execution policy, and broker validation. Gemini cannot
submit the order itself.

## AUREX Intelligence Core

AIC is composed in `src/aurex/aic/runtime.py` after core runtime readiness. It is additive and its
background failures do not stop trade monitoring.

### AIC components

| Module | Responsibility |
|---|---|
| `capture.py` | MT5-backed chart capture across M1 through D1 |
| `vision.py` | Local OpenCV/NumPy/Pillow visual measurements |
| `institutional.py` | Fuses visual and existing structure evidence |
| `confidence.py` | Explainable 0-100 confidence calculation |
| `learning.py` | Stores normalized open/closed trade intelligence |
| `memory.py` | Searches by symbol, timeframe, strategy, outcome, pattern, and confidence |
| `patterns.py` | Pattern classification and performance statistics |
| `replay.py` | Reconstructs before-entry, entry, lifecycle, and exit evidence |
| `reporting.py` | Daily, weekly, monthly, quarterly, and yearly reports |
| `self_improvement.py` | Evidence-only daily review and recommendations |
| `crypto.py` | Broker-backed crypto quote and multi-timeframe confluence analysis |
| `storage.py` | Deterministic artifact paths under `data/aic/` |

AIC subscribes to execution and position lifecycle events. It captures charts before, during, and
after trades, reconciles broker history, stores outcomes, updates patterns, and produces reports.
It does not retrain a model or mutate risk/strategy settings automatically.

### Scheduled AIC work

- During-trade chart capture: every five minutes.
- Closed-position reconciliation: every minute.
- Intelligence review/report cycle: daily.

### Crypto analyzer

The crypto analyzer resolves a requested pair against broker symbols, reads current MT5 bid/ask
and timestamp, loads multiple timeframes, computes indicators and structure, gathers strategy
votes, and returns AUREX confluence. It cannot analyze or trade a pair the connected broker does
not expose. It must never fabricate a quote.

## Gemini Intelligence Layer

`src/aurex/aic/gemini.py` defines a provider-neutral `IntelligenceProvider` protocol and the
current `GeminiIntelligenceProvider`. Adding another provider should require a new adapter, not a
rewrite of Telegram, AIC, risk, or execution.

The current adapter uses the official `google-genai` SDK and the source-configured primary and
fallback Gemini models. It supports text, chart-image input, structured JSON responses, confidence
levels, and constrained control-directive planning.

### Retrieval-first order

Before requesting Gemini reasoning, AUREX searches:

1. AIC trade memory.
2. Account-scoped knowledge records.
3. Internal Markdown documentation.
4. Previously validated high-confidence solutions.

Reusable validated knowledge may answer the request without an API call. High-confidence,
grounded results with verifiable evidence are stored in `aic_validated_knowledge` and cached for a
bounded period. Low-confidence results request clarification rather than inventing missing facts.

### Structured learning

AUREX stores validated application knowledge with fields such as timestamp, topic, category,
problem, solution, confidence, source, outcome, tags, related module, grounded state, and reuse
count. This is retrieval memory, not self-training or model-weight modification.

### Image analysis

Telegram can send JPEG, PNG, or WebP chart images up to the configured 10 MB limit. Gemini is asked
to discuss only visible evidence, including trend, BOS, CHoCH, liquidity, supply/demand,
support/resistance, possible entry areas, stop loss, take profit, invalidation, and bias. Unreadable
labels or prices must be reported as unreadable.

### Gemini failure behavior

Provider errors, quota/rate limits, unavailable models, timeouts, or an absent key produce a
graceful intelligence-unavailable response. MT5, risk, trading, monitoring, and the deterministic
Telegram router continue running.

## Telegram Operator Control Center

The production Telegram path is:

```text
Telegram update
  -> TelegramOperatorPoller
  -> authorization check
  -> TelegramControlCenter or AurexConversationAssistant
  -> allow-listed AUREX service adapter
  -> confirmation/session state when mutation is requested
  -> existing runtime/risk/execution service
```

### Persistent dashboard

Each chat owns one persisted dashboard message in `data/telegram/operator_state.json`. Normal
navigation edits the tapped message with `editMessageText` instead of creating a new message for
every button. Critical incidents can be delivered as new alerts. Informational/debug traffic stays
in the dashboard activity stream or logs according to notification policy.

Main desks:

| Desk | Features |
|---|---|
| Dashboard | Readiness, mode, account, symbols, strategies, scheduler, AIC status |
| Trading | Positions, pending orders, strategies, markets, MT5, pause/resume, manual actions |
| Portfolio | Current positions/orders, today's trades, and performance |
| Analysis | Market analysis, exact-timeframe charts, crypto, patterns, memory, replay, confidence |
| Reports | Daily/weekly/monthly performance, health, risk, strategy and intelligence reports |
| Settings | Mode, risk, symbols, timeframes, alerts, security, stored-login controls |
| Guide | In-bot feature and natural-language guide |

### Natural-language examples

```text
Balance
Open trades
What trades are active?
Show today's performance
Analyze Gold M15
Analyze Bitcoin H1
Current price of Ethereum
Gold H4 chart
Why did you enter?
Why was my order rejected?
Replay last trade
Search memory for Gold trades
What did you learn today?
Alert me when Bitcoin reaches 63900
Buy BTC M5 with 0.02 lot
Close position #123456
Close all active trades
Set risk per trade to 1%
Disable strategy ema_pullback_scalper
```

Known local intents are handled immediately without Gemini. Unfamiliar wording can be translated
by Gemini into one allow-listed directive; the local router parses that directive again before any
action is considered.

### Confirmation and authorization

- Only chat IDs listed in `AUREX_TELEGRAM_ADMIN_CHAT_IDS` are authorized.
- Read-only requests run immediately.
- Mode, risk, strategy, runtime, logout, order, and position changes require confirmation.
- Sensitive live trading actions require the stricter confirmation path and expiring idempotency
  state.
- Password messages used by the login wizard are deleted immediately where Telegram permits.
- Control actions are append-only audited with secret-like fields redacted.

### Notification policy

| Classification | Default destination |
|---|---|
| Critical | New Telegram alert unless muted by authorized policy |
| Important | Dashboard activity; trade pushes depend on preference |
| Informational | Dashboard activity only |
| Debug | JSONL log only |

Events wired for runtime notifications include completed/failed execution, pipeline failure, risk
rejection, position close, broker disconnect, and daily report generation. Duplicate/repeated
events are throttled by notification and pipeline policies.

## MT5 and Broker Integration

MT5 support uses the official `MetaTrader5` Python package and a broker-neutral adapter boundary.
Windows is required for the production MT5 Python terminal integration.

### Multiple MT5 terminals

When a server has more than one MT5 installation, never rely on whichever terminal Python finds
first. Set an exact executable path:

```dotenv
AUREX_MT5_TERMINAL_PATH=C:\Program Files\Your MT5 Folder\terminal64.exe
```

Before starting AUREX:

1. Open that exact terminal installation.
2. Log into the intended account in MT5.
3. Enable Algo Trading and confirm the account permits expert trading.
4. Ensure Market Watch exposes the required symbols.
5. Set profile `account_id`, `broker`, and `server` to the discovered account.
6. Set each canonical symbol's `broker_symbol` to the exact broker name.
7. Start one AUREX runtime only and read the readiness report.

The readiness validator checks terminal connection, broker login, profile validity,
account/server identity, symbol visibility/tradeability, enabled plugins, historical risk state,
runtime context, scheduler, and mode.

### Symbol mapping

AUREX strategies use canonical IDs while MT5 uses broker-specific names:

```json
"symbol_configuration": {
  "XAUUSDC": {"broker_symbol": "XAUUSDm", "min_volume": "0.01"},
  "BTCUSDC": {"broker_symbol": "BTCUSDm", "min_volume": "0.01"}
}
```

Use names discovered from the intended terminal. Never copy suffixes from another broker.

### Account switching

Switching the login inside MT5 is not enough. Update the private profile identity and revalidate
mode, symbols, risk, and live acceptance. Stop the runtime cleanly before changing terminals or
accounts, then restart and verify the readiness report before allowing execution.

## Configuration

AUREX has two relevant configuration layers:

- `config/base.json` and named profile templates describe broad application capabilities.
- `config/runtime_profile.json` is the active strict trading runtime profile.

The active runtime does not infer a live profile from loose defaults. Missing or invalid required
fields place it in monitoring mode.

### Environment variables

Copy `.env.example` to `.env` and edit only the local copy.

| Variable | Purpose |
|---|---|
| `AUREX_ENVIRONMENT` | Environment label |
| `AUREX_PROFILE` | Profile label used by surrounding configuration |
| `AUREX_LOG_LEVEL` | Logging level |
| `AUREX_TELEGRAM_TOKEN` | BotFather bot token |
| `AUREX_TELEGRAM_ADMIN_CHAT_IDS` | Comma-separated authorized numeric chat IDs |
| `AUREX_MT5_TERMINAL_PATH` | Exact `terminal64.exe` path |
| `GEMINI_API_KEY` | Google AI Studio/API key for Gemini |

Never commit `.env`, paste keys into Telegram, log them, or put them in the runtime profile.

### Runtime profile

Start from the tracked safe template:

```powershell
Copy-Item config\runtime_profile.example.json config\runtime_profile.json
```

Then edit account identity, broker symbol mappings, mode, strategies, timeframes, notification
preferences, and risk policy. The active profile and its audit/history are ignored by Git because
they can contain deployment-specific account information.

Profile fields:

| Group | Fields |
|---|---|
| Identity | `runtime_mode`, `account_id`, `broker`, `server`, `profile_name` |
| Market | `enabled_symbols`, `enabled_timeframes`, `symbol_configuration` |
| Strategies | enabled/disabled IDs, priorities, maximum count, default state |
| Loss protection | `strategy_loss_limit`, `strategy_pause_minutes` |
| Risk | Complete `risk_policy` object described above |
| Timing | market polling, structure update, strategy evaluation, health intervals |
| Context | trading schedule, news filter, recovery settings |
| Notifications | enabled state, chat IDs, retries, category/preferences |

The `.env` Telegram values overlay notification token/chat authorization at runtime; the token is
never stored in JSON.

## Fresh-Machine Installation

### Prerequisites

- Windows 10/11 or Windows Server suitable for the official MT5 terminal.
- 64-bit Python 3.12.
- MetaTrader 5 installed and logged into the intended account.
- Git for normal cloning/pushing.
- A Telegram bot token and authorized numeric chat ID when Telegram is required.
- A Gemini API key when generative/image intelligence is required.

### Clone and install

```powershell
git clone https://github.com/jibix205/AUREX.git
cd AUREX
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,mt5]"
```

Or use:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

### Create local private configuration

```powershell
Copy-Item .env.example .env
Copy-Item config\runtime_profile.example.json config\runtime_profile.json
notepad .env
notepad config\runtime_profile.json
```

Do not copy another machine's account profile blindly. Broker name, server, symbols, volume limits,
terminal path, and account type must match the new MT5 session.

### Restore optional historical state

GitHub contains source, tests, safe templates, and documentation. It deliberately does not contain
trade memory or credentials. To continue with previous AIC memory, securely copy a backup archive
and restore it before startup:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -Archive C:\secure\aurex-backup.zip -WhatIfOnly
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -Archive C:\secure\aurex-backup.zip
```

### Validate before startup

```powershell
.\.venv\Scripts\python.exe -m compileall -q src scripts
.\.venv\Scripts\python.exe -m pytest -q
```

Then start in `paper` mode first and inspect the readiness report.

## Starting and Stopping AUREX

### Normal PowerShell start

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_runtime.ps1
```

### Direct start

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m aurex.runtime.app
```

### Visible persistent CMD window

```cmd
cmd /k "title AUREX Control Center && cd /d C:\path\to\AUREX && set PYTHONPATH=src && .venv\Scripts\python.exe -m aurex.runtime.app"
```

Use `/start` in the authorized Telegram chat after the runtime reports that polling started.

### Stop

Preferred: focus the runtime console and press `Ctrl+C`. This allows scheduler, Telegram polling,
broker adapters, and persistence to shut down cleanly.

Emergency process stop:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop_runtime.ps1
```

The emergency script force-stops matching Python processes, so do not use it as the normal path.
Never run two AUREX runtime processes against the same account/database.

### Verify one running instance

```powershell
Get-CimInstance Win32_Process |
  Where-Object { $_.CommandLine -match "aurex\.runtime\.app" } |
  Select-Object ProcessId, ParentProcessId, CreationDate, CommandLine
```

## Build, Test, and Release

### Compile Python

```powershell
.\.venv\Scripts\python.exe -m compileall -q src scripts
```

### Lint

```powershell
.\.venv\Scripts\python.exe -m ruff check src tests scripts
```

Some legacy compact modules may still carry baseline style debt. Do not hide new warnings; scope
cleanup carefully so unrelated runtime behavior is not changed during a release backup.

### Test

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The Windows DPAPI round-trip test can be skipped when its target-host prerequisite is unavailable.
All other deterministic unit, integration, regression, performance, Telegram, AIC, risk,
execution, packaging, and architecture tests should pass.

### Build wheel

```powershell
New-Item -ItemType Directory -Force dist | Out-Null
.\.venv\Scripts\python.exe -m pip wheel . --no-deps --wheel-dir dist
```

### Build secret-free source archive

```powershell
.\.venv\Scripts\python.exe scripts\build_release.py
```

This creates `dist/aurex-paper-mvp.zip` and excludes `.env`, active runtime profiles, profile
history, databases, logs, credential/secret/token-named files, bytecode, and runtime state. The
historical filename is retained for compatibility with the packaging test; the contents represent
the current complete source, not only the original paper MVP.

## Persistence, Backup, and Migration

### Local state paths

| Path | Contents | In Git? |
|---|---|---|
| `.env` | Telegram, MT5 path, Gemini key | No |
| `config/runtime_profile.json` | Active account/mode/risk/strategy profile | No |
| `config/history/` | Profile snapshots | No |
| `config/runtime_profile_audit.jsonl` | Profile mutation audit | No |
| `data/database/aurex.db` | Event audit and knowledge records | No |
| `data/telegram/operator_state.json` | Dashboard, preferences, context, pending actions | No |
| `data/aic/` | Charts, analysis, reports, replay, patterns, memory artifacts | No |
| `logs/application/aurex.jsonl` | Structured runtime log | No |
| `src/`, `tests/`, `docs/`, safe config examples | Portable source | Yes |

### SQLite schema

`data/database/aurex.db` uses WAL mode and currently contains:

- `schema_migrations`: installed schema versions.
- `event_audit`: immutable domain events with correlation/account scope.
- `knowledge_records`: latest category/key/account projections stored as JSON.

Important knowledge includes broker capabilities, market health/structure, AI decisions, risk
decisions, executions, position lifecycle, strategy orchestration, AIC trades/reports/patterns,
validated Gemini knowledge, cache records, and strategy circuit-breaker state.

### Backup

Stop AUREX cleanly or otherwise ensure a consistent SQLite snapshot, then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Destination C:\secure\AUREX-backups
```

The backup script includes configuration, paper data, and the main SQLite database. It does not
back up `.env`; store `.env` separately in an encrypted secret manager or protected offline vault.
Do not commit a backup ZIP to GitHub.

### Restore

Always validate first:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -Archive C:\secure\AUREX-backups\aurex-backup-TIMESTAMP.zip -WhatIfOnly
```

Stop AUREX, make a second safety copy, restore, validate database/profile ownership, then start in
monitoring or paper mode before returning to demo/live operation.

## Operations and Diagnostics

### Logs

Follow the structured log:

```powershell
Get-Content logs\application\aurex.jsonl -Wait -Tail 100
```

Show warnings/errors:

```powershell
Get-Content logs\application\aurex.jsonl |
  ForEach-Object { try { $_ | ConvertFrom-Json } catch {} } |
  Where-Object { $_.level -in @("WARNING", "ERROR", "CRITICAL") } |
  Select-Object timestamp, level, logger, message
```

Healthy startup normally includes:

- MT5 terminal connected.
- Broker account discovered.
- Runtime profile and account/server match.
- Configured symbols visible and tradeable.
- Strategy plugins loaded.
- Account risk and historical state ready.
- Scheduler initialized.
- Correct paper/demo/live mode.
- AIC composed.
- Telegram polling started when configured.
- Strategy cycle/heartbeat with `errors=0`.

### Why no trade was opened

No trade is not automatically a malfunction. Read the stage counts in the pipeline log:

```text
setups -> coordinated/news/adaptive -> ai_approved -> risk_approved -> executions
```

Check these causes in order:

1. Wrong MT5 terminal or account/profile mismatch.
2. Runtime in monitoring mode or scheduler paused.
3. Symbol mapping wrong, symbol hidden, market closed, or quote stale.
4. Insufficient completed candles for the requested timeframe.
5. No strategy setup met its deterministic rules.
6. Same-symbol directional conflict or proposal limit.
7. News/session/schedule/market-health rejection.
8. Adaptive or deterministic AI rejection.
9. Fixed lot exceeds per-trade risk for the current stop distance.
10. Insufficient balance/free margin despite high leverage.
11. Portfolio, symbol, asset-class, drawdown, correlation, or leverage limit reached.
12. Strategy in its 30-minute loss pause.
13. Execution/rejection cooldown active.
14. Demo/live account type does not match mode.
15. Live acceptance missing for the current account.
16. MT5 Algo Trading/expert permissions disabled.
17. Broker rejected stops, volume, price, session, or order type.

Never weaken risk limits just to force visible activity. Use logs, Telegram Risk/Trades/Strategies,
and paper/demo validation to identify the rejecting stage.

### Telegram does not respond

1. Confirm one AUREX runtime process.
2. Confirm `AUREX_TELEGRAM_TOKEN` and authorized chat IDs are present in `.env`.
3. Search logs for `Telegram operator control center polling started`.
4. Ensure another process is not polling the same bot token.
5. Send `/start` from the authorized account.
6. Confirm outbound HTTPS/DNS access to Telegram.
7. Inspect callback/transport errors in the JSONL log.

Normal button navigation edits the persistent dashboard; it may look like the same message changed
rather than a new response arriving.

### Gemini is unavailable

1. Confirm `GEMINI_API_KEY` exists only in `.env` and restart AUREX.
2. Confirm the official `google-genai` dependency is installed.
3. Inspect warning logs for HTTP status, quota, timeout, or model fallback.
4. Try a deterministic command such as `Balance`; it should work without Gemini.
5. Retry image analysis with JPEG/PNG/WebP under 10 MB and a clear symbol/timeframe caption.

Gemini failure must not stop MT5, risk, scheduler, Telegram local intents, or trade monitoring.

### Wrong account when two MT5 terminals are open

1. Stop AUREX cleanly.
2. Locate the exact desired `terminal64.exe`.
3. Update `AUREX_MT5_TERMINAL_PATH`.
4. Open/log into that terminal.
5. Update profile account, broker, server, and symbol mapping.
6. Restart and compare every readiness identity line with MT5.

Do not change only the visible MT5 login while leaving an old runtime profile active.

### Runtime recovery

- AIC reconciles known AUREX positions against MT5 deal history.
- SQLite preserves knowledge and circuit-breaker state across restart.
- Telegram operator state preserves dashboard navigation and bounded context.
- In-memory execution/rejection cooldowns do not survive restart.
- If historical risk state is unavailable, the runtime reports an operator-initialized baseline;
  investigate and restore the correct database before relying on period loss limits.

## Repository Map

```text
AUREX/
|-- .env.example                 Safe environment template
|-- config/
|   |-- base.json                Broad application configuration
|   |-- runtime_profile.example.json
|   `-- profiles/                Safe named profile templates
|-- docs/                        Architecture, AIC, Telegram, security notes
|-- scripts/                     Install, run, stop, validate, backup, restore, release
|-- src/aurex/
|   |-- ai/                      Deterministic AI decision engine
|   |-- ai_adaptive/             Adaptive proposal scoring/limits
|   |-- aic/                     Charts, vision, Gemini, memory, learning, replay, reports
|   |-- analytics/               Historical performance aggregation
|   |-- confluence/              Multi-timeframe confluence
|   |-- core/                    Contracts, events, config, logging, identifiers
|   |-- execution/               Mode policy, order execution, position management
|   |-- health/                  Health checks and recovery recommendations
|   |-- infrastructure/          MT5 broker and SQLite adapters
|   |-- intelligence/            Event bus and subscriptions
|   |-- learning/                Dataset/model registry foundations
|   |-- lifecycle/               Break-even, trailing, scaling, monitoring
|   |-- market/                  Ticks, candles, cache, health/intelligence
|   |-- news/ and news_filter/   News context and proposal policy
|   |-- notifications/           Classification, formatting, Telegram delivery
|   |-- observability/           Metrics
|   |-- orchestration/           Strategy orchestration contracts
|   |-- plugins/                 Discovery, compatibility, registry, lifecycle audit
|   |-- recovery/                Recovery policies and reconciliation
|   |-- reports/                 General reports/exporters
|   |-- risk/                    Institutional risk and sizing
|   |-- runtime/                 Production composition and readiness
|   |-- scheduler/               Runtime jobs
|   |-- secrets/ and security/   DPAPI/provider abstractions
|   |-- strategies/              Fourteen packaged strategy plugins
|   |-- strategy_coordinator/    Ranking/conflict/limit handling
|   |-- strategy_data/           Indicators, price action, sessions
|   |-- strategy_performance/    Journals, statistics, loss circuit breaker
|   |-- structure/               Market structure engine
|   `-- telegram/                Persistent UI, conversation, controls, reports
|-- tests/                       Unit, integration, regression, performance
`-- pyproject.toml               Package metadata, dependencies, entry points
```

### First files for a new coding agent

Read these in order:

1. `README.md`
2. `pyproject.toml`
3. `config/runtime_profile.example.json`
4. `src/aurex/runtime/app.py`
5. `src/aurex/runtime/trading_pipeline.py`
6. `src/aurex/risk/engine.py` and `src/aurex/risk/models.py`
7. `src/aurex/infrastructure/broker/gateway.py`
8. `src/aurex/telegram/intelligence.py`
9. `src/aurex/telegram/control_center.py`
10. `src/aurex/aic/gemini.py` and `src/aurex/aic/runtime.py`
11. Tests nearest the component being changed

The older architecture documents preserve project history and some planned terminology. The
runtime source and this handoff are authoritative when an older document says a currently
implemented component is still future work.

## Engineering Rules

1. Preserve the strategy -> AI -> risk -> execution -> broker boundary.
2. Never give Gemini, Telegram, a strategy, or analytics direct MT5 order authority.
3. Never log, commit, return, or persist raw secrets in events/knowledge.
4. Keep `.env`, active profiles, databases, logs, AIC artifacts, and Telegram state out of Git.
5. Bind MT5 by exact terminal path when multiple installations exist.
6. Treat account ID, broker, server, symbols, volume, tick value, and margin as discovered facts.
7. Keep every proposal/trade attributable to its originating strategy.
8. Preserve the per-strategy loss pause; do not globally stop unrelated strategies.
9. Do not loosen risk or confirmations to make the system trade more often.
10. Keep provider failures isolated from core trading and monitoring.
11. Add focused tests for every behavioral change and run the full suite before publishing.
12. Inspect existing user changes before editing; do not discard unrelated work.
13. Restart a live runtime only after checking current positions/orders and account identity.
14. Never claim profitability from passing tests or a short trade history.

## Handoff Checklist

Before leaving one machine:

- Compile source and run the complete tests.
- Build the secret-free source archive.
- Commit and push source, tests, safe templates, and this README.
- Confirm `.env`, runtime profile, database, logs, and account data were not pushed.
- Stop AUREX cleanly if the host is being retired.
- Create a secure operational backup with `scripts/backup.ps1`.
- Store `.env` separately in an encrypted vault.
- Record which exact MT5 installer/terminal and broker server will be used next.

On the next machine:

- Clone the GitHub repository.
- Install Python 3.12 and dependencies.
- Install/open the intended MT5 terminal and log into the intended account.
- Create `.env` and `config/runtime_profile.json` from safe templates.
- Restore the secure data backup if historical memory is needed.
- Start in paper mode.
- Verify all readiness identities, symbols, plugins, Telegram, AIC, and logs.
- Validate demo execution before considering live mode.
- Complete account-specific live acceptance only after reviewing risk and available margin.

Source control preserves AUREX's code and engineering context. A secure runtime backup preserves
where its operational memory stopped. Both are required for a true machine-to-machine migration.

## Additional Documentation

- [Installation](INSTALL.md)
- [Windows deployment](WINDOWS_DEPLOYMENT.md)
- [MT5 setup](MT5_SETUP.md)
- [Telegram setup](TELEGRAM_SETUP.md)
- [Runtime configuration](RUNTIME_CONFIGURATION.md)
- [Backup](BACKUP.md)
- [Recovery](RECOVERY.md)
- [FAQ](FAQ.md)
- [Telegram assistant](docs/TELEGRAM_ASSISTANT.md)
- [AIC architecture](docs/aic/ARCHITECTURE.md)
- [AIC developer guide](docs/aic/DEVELOPER_GUIDE.md)
- [AIC user guide](docs/aic/USER_GUIDE.md)
- [AIC API](docs/aic/API.md)
- [Revised architecture history](docs/architecture/REVISED_ARCHITECTURE.md)
- [Implementation progress](docs/IMPLEMENTATION_PROGRESS.md)
