# AUREX Revised Architecture

## Architectural decisions incorporated before Module 1

### Plugin-oriented strategy layer
Strategies are independently deployable plugins implementing `StrategyPlugin`. The future Strategy Manager resolves active plugins from a selected configuration profile, passes each a normalized `StrategyContext`, and receives `TradeProposal` objects. Plugins cannot directly call a broker or bypass risk controls. Initial plugin families may include SMC, ICT, trend-following, scalping, breakout, mean-reversion, and deterministic/model-based AI strategies.

### Broker abstraction and universal discovery
All terminal/API integrations implement `BrokerAdapter`; MetaTrader 5 is the first adapter, not a system-wide dependency. Broker inspection creates a normalized `BrokerSnapshot` containing broker/server/account identity and per-instrument specifications: broker naming, asset type, digits, tick size/value, contract size, volume limits, execution metadata, and broker-derived schedules. A Symbol Resolution service will map canonical symbols such as `XAUUSD` to discovered broker symbols such as `XAUUSD.a` without source changes.

The execution layer will rely on normalized contract specifications rather than fixed pip, lot, margin, or session assumptions. Asset classification supports forex, metals, indices, commodities, energies, crypto, stocks, CFDs, and unknown/custom types. Market schedules are derived from broker data where available. Crypto may be recognized as continuously tradable, subject to broker-provided session data.

### Market State and AI Decision Engine
The Market State Engine produces structured classifications—trending, ranging, high/low volatility, expansion, consolidation, news impact, overlap, and low liquidity. It is a mandatory input to strategy evaluation and central filtering, while exact blocking behavior remains profile-configurable.

The AI Decision Engine is a stable contract rather than a fixed model. Its first implementation is deterministic and returns confidence, classification, ranking, filter decision, entry/exit quality, risk, session, and probability scores. A future trained model implements the same contract and preserves all downstream interfaces.

### Profiles and operational flexibility
Profiles are named configuration overlays: demo, live, conservative, balanced, aggressive, scalping, swing, and custom. They control behavior without code changes. Safeguards are configurable policies, not arbitrary hardcoded operational restrictions. The platform still preserves non-bypassable technical integrity: execution must be intentional, auditable, valid for the broker, and processed through the configured risk authority.

### Telegram control plane
Telegram is an authenticated remote management interface with both commands and inline-button flows. It will manage accounts, profiles, strategies, symbols, risk/lot sizing, sessions, news, AI thresholds, automation, trades, reports, screenshots, diagnostics, broker details, and service controls. Telegram outages must never impair safe local trade monitoring or position management. All remote actions are permission-checked and audited.

### Validation-first progression
Replay, historical backtesting, walk-forward testing, optimization, and simulation precede live execution in the build sequence. They are capabilities and recommended workflow stages—not a fixed-duration gate. Demo and live operational choices remain profile/configuration decisions.

## Updated system flow

```text
Broker Adapters (MT5 first) ──> Broker Discovery / Symbol Resolution
                                      │
Market Data ──> Market State ──> Strategy Manager ──> Plugin Strategies
                                      │                     │
                                      │                Trade Proposals
                                      ▼                     ▼
                             AI Decision Engine ──> Central Filters
                                                           │
                                      Risk / Portfolio / Account Protection
                                                           │
                                              Broker-neutral Execution
                                                           │
                                      Journal / Dataset / Analytics / Events
                                                           │
                                  Telegram Console / Reports / Monitoring
```

## Updated module dependency rules

1. Strategy plugins depend only on contracts and normalized context, never MT5 or execution adapters.
2. Brokers are infrastructure adapters; only broker-neutral application services may invoke them.
3. The AI Decision Engine, Market State Engine, and Risk Manager are independently replaceable services.
4. The execution service receives only centrally approved execution intents.
5. Journal, dataset, notification, and analytics consume lifecycle events and cannot delay order handling.
6. Configurations select plugins, profiles, and policies; they must not require source edits for normal operations.

## Updated build roadmap

1. Project Foundation **(current)**
2. Configuration Profiles and Configuration Manager
3. Structured Logging, Event Bus, and Database Foundation
4. Broker Contracts, MT5 Adapter, Universal Broker Discovery, Symbol Resolution
5. Market Data, Broker-derived Sessions, Spread and Account Services
6. Replay Engine, Historical Data Store, Simulation, Backtesting, Walk-Forward, Optimization Framework
7. Market Structure, Liquidity, OB, FVG, Supply/Demand, Trend, and Market State Engines
8. Strategy Plugin Manager and initial deterministic strategy plugins
9. Deterministic AI Decision Engine and scoring/ranking pipeline
10. Risk, portfolio exposure, account protection, and broker-neutral execution services
11. Position management, reconciliation, recovery, and screenshots
12. Trade journal, AI dataset collection, performance analytics, and reports
13. News integration and configurable news policies
14. Telegram interactive control center and notification services
15. Production monitoring, backups, security hardening, operational runbooks, and staged rollout tooling

## Future scaling path

The same contracts support: multiple accounts per broker adapter; multiple broker adapters; isolated strategy configurations; parallel strategy evaluation; PostgreSQL migration; worker processes; a local FastAPI status/control API; and model-serving implementations for the AI Decision Engine. These changes extend adapters and orchestration rather than requiring a redesign of strategy, risk, or execution logic.

# Intelligence-Core Enhancement Addendum

## Central Intelligence Core and event-first communication

AUREX is an intelligent trading operating system centered on an **Intelligence Core**. It will be the application-level event coordinator, context registry, policy-routing boundary, and audit source. Modules publish immutable domain events and subscribe to the event types they require. Direct calls remain permitted only where a synchronous answer is necessary (for example, a risk decision required before execution); even those outcomes are published as events.

```text
Adapters / Plugins ── publish ──> Intelligence Core Event Bus ── dispatch ──> Subscribers
       │                                  │                                  │
       │                                  ├─ Context / account isolation       ├─ Journal
       │                                  ├─ Correlation / audit               ├─ Telegram
       │                                  ├─ Health / recovery                 ├─ Analytics
       └─ synchronous contracts only ─────┴─ Safety policy routing             └─ AI data
```

The core will provide bounded queues, subscriber isolation, failure events, event versioning, correlation/account IDs, and a dead-letter/audit path. It is not a hidden global singleton: it is composed explicitly at startup and injected into services.

## Expanded operating modes

`OperatingMode` is a configuration-selected operating policy, not a strategy. Supported modes are Observation, Paper Trading, Demo Trading, Live Trading, Replay, Backtest, Optimization, AI Learning, and Simulation. Execution adapters will enforce the mode through a policy supplied by the Intelligence Core: analysis modes produce observations/proposals; paper and simulation modes use virtual execution; demo/live modes use authorized broker execution. The architecture imposes no arbitrary evaluation duration.

## Account isolation model

A future Multi-Account Engine owns one independent account runtime per configured account. Each runtime has its own profile/configuration, broker adapter instance, strategy set, symbol universe, schedules, risk limits, AI statistics, event correlation namespace, journal/performance partition, and notification policy. Shared process resources do not imply shared portfolio state. Cross-account actions require explicit future portfolio-level configuration.

## Market Intelligence Engine

Market Intelligence extends basic trend analysis into normalized classifications for trending/strong/weak trend, range, accumulation, distribution, expansion, consolidation, high/low liquidity, high/low volatility, stop-hunt/manipulation conditions, session transitions, news volatility, weekend conditions, and instrument/session context (crypto continuous, forex, indices, metals). It publishes account- and symbol-scoped intelligence snapshots consumed by strategy, AI, risk, execution scheduling, and Telegram analysis views.

## Universal Symbol Engine

The Symbol Engine will normalize broker-specific instrument names to canonical internal identifiers using discovered specifications plus configurable aliases. It must resolve forms such as `GOLD`, `XAUUSDm`, `XAUUSDc`, `XAUUSD.pro`, `BTCUSD.cash`, `US30.cash`, and broker suffix/prefix variants. Canonical representation never assumes that a broker's display name is a universal symbol. Discovery metadata remains authoritative for tradeability, precision, stops/freeze levels, volume constraints, execution type, commissions, swaps, margin, permissions, and schedules.

## Full plugin ecosystem

A common plugin lifecycle/discovery model will ultimately support broker, strategy, AI, indicator, notification, risk, news-provider, data-provider, and analytics plugins. Plugin manifests will declare identity, version, capabilities, configuration schema, and compatibility. Plugins receive scoped interfaces and event subscriptions rather than unrestricted application internals.

## Self-monitoring and recovery

The Operations/Health subsystem will continuously publish health snapshots for CPU, memory, disk, network, latency, MT5/broker, Telegram, database, scheduler, and connection quality. Recovery policies are configurable and safe: retry/reconnect/reinitialize where idempotent; pause affected account automation when unsafe; then notify the user with diagnosis and action history. Health failure in one account must not silently affect other account runtimes.

## Telegram Control Center

Telegram is an authenticated account-scoped control plane offering both text commands and inline workflows. It will expose profile/mode/account/broker/symbol/strategy/risk/schedule/notification/AI controls plus health, diagnostics, analysis, charts, positions, orders, history, journals, reports, logs, and service controls. Commands are translated into validated configuration or operational intents, authorized, audited, and routed through the Intelligence Core; Telegram never gains a direct bypass around risk and execution policy.

# Memory, Knowledge, Observability, and Discovery Addendum

## Operational memory and Knowledge Base

AUREX maintains **operational memory**, distinct from machine learning. The Knowledge Base is a queryable, account-scoped, structured projection of immutable events and summaries. It retains broker discoveries/capabilities, symbol mappings/specifications, connection and execution failures, VPS/Telegram/database health history, configuration changes, strategy/AI/risk statistics, account snapshots, market classifications, journal summaries, and performance summaries. A module queries a stored projection where appropriate instead of re-discovering or recalculating known facts; the source event remains the audit record.

The initial SQLite implementation is deliberately simple and portable. It uses append-only event audit storage plus versioned knowledge records with JSON payloads, timestamps, account scope, source event ID, and category/key indexes. A later PostgreSQL projection or specialized time-series store may implement the same repository contracts.

## Feature flags

Feature flags are validated configuration policies, scoped globally and later optionally by account/profile. Flags govern availability of major subsystems—AI, news, Telegram, multi-account, backtesting, replay, optimization, strategy/broker/risk plugins—without source changes. A disabled feature does not erase configuration or historical knowledge. Feature checks occur at orchestration boundaries; they are not scattered as arbitrary conditional logic.

## Observability

The Intelligence Core records structured counters, gauges, and timing observations. Initial metric names cover order submissions/rejections, broker/MT5 latency, Telegram latency, event queue depth, database writes, strategy evaluation, AI scoring, and risk approval. Metrics include tags such as account, plugin, symbol, and outcome where bounded cardinality is maintained. Future Telegram and dashboard views consume the same metric snapshots.

## Plugin discovery

Plugin discovery is contract- and manifest-based. The future Plugin Registry will discover installed entry points and configured local plugins, validate declared capabilities/version/configuration schema, and register scoped plugin instances. Discovery never grants execution privileges: every plugin remains behind its contract, feature flag, account scope, and Intelligence Core routing.

## Event Bus as the system heart

Every significant lifecycle operation publishes immutable domain events, including market updates/classifications, signals, risk decisions, order/position lifecycle, account updates, commands, configuration changes, health warnings, service lifecycle, broker connectivity, and backup completion. The bus supports async subscribers, bounded queues, event versioning, correlation/causation/account IDs, isolated subscriber failure events, and audit persistence. The in-process implementation is intentionally contract-first so an external queue can later replace it without redesign.

# Broker Capability Report Implementation Note

Module 4 introduces the first broker plugin foundation, `BrokerAdapter`, the MT5 adapter, a Python entry-point broker plugin registry (`aurex.brokers`), and the Universal Symbol Engine. On successful MT5 discovery, a versioned normalized Broker Capability Report is stored in the Knowledge Base under `broker_capability_report`, keyed and account-scoped by discovered account number. A `broker.connected` event publishes a small report reference and diagnostics summary; subscribers can query the persisted report instead of performing duplicate terminal inspection.

The report preserves execution-facing broker symbols alongside canonical symbols and covers account/terminal details, connection latency, permissions, contract/volume/tick/precision/stop/freeze/margin/swap/execution data, and broker-provided session intervals where the active terminal gateway exposes them. The official MT5 Python gateway has a capability boundary for session enumeration because availability varies by terminal/package build; unsupported session APIs return no intervals rather than invented schedules. Crypto is considered continuous only when classified as crypto and no broker-supplied session restriction exists.

# Market Data and Intelligence Foundation Implementation Note

Module 5 establishes the broker-neutral Market Data Engine as the single validated market-data source. A `MarketDataGateway` supplies normalized tick candidates; the engine supports one-batch polling, bounded reconnect/retry, and a cancellable continuous `run_live` polling subscription. Valid ticks update the in-memory cache, construct configured OHLCV candles, publish `market.updated` and `candle.completed`, and trigger first-stage freshness/availability intelligence. Invalid, duplicate, or out-of-order ticks are rejected before cache/event consumers can observe them. Market-health changes are persisted as account-scoped `market_health` Knowledge Base records and emitted as health/stale events.

# Market Structure and Institutional Intelligence Implementation Note

Module 6 adds a completed-candle-only, broker-neutral Market Structure Engine. It confirms pivots after a configurable symmetric candle window; it never predicts future pivots. Per-symbol/timeframe structure state includes confirmed internal/external swings, HH/HL/LH/LL labels, structural trend/confidence, liquidity areas, dealing range, equilibrium, and premium/discount classification. It emits structural, break, and liquidity observations through the Intelligence Core and persists the current state as account-scoped `market_structure` knowledge. These observations are descriptive only and have no order, signal, risk, or AI-decision behavior.

# AI Decision Intelligence Implementation Note

Module 7 implements the first replaceable AI Decision Engine as a deterministic, explainable scoring implementation of the stable `AIDecisionEngine` contract. It receives only supplied normalized context and a `TradeProposal`; it never retrieves broker data, creates proposals, grants risk approval, or executes orders. Independent structure, liquidity, market-health, session, spread, volatility, and risk-suitability scorers produce bounded scores plus explanations. The aggregate result records a transparent recommendation (`strong`, `accept`, `watch`, or `reject`) and is persisted as immutable timestamp-keyed `ai_decision` operational knowledge while publishing AI decision/score events.

# Institutional Risk Management Implementation Note

Module 8 adds the broker-neutral, non-execution final risk authority. `InstitutionalRiskEngine` accepts a fully normalized `RiskRequest`, account snapshot, and immutable policy; it does not access MT5. It independently sizes volume, validates broker price/volume restrictions, evaluates account loss/drawdown/margin/exposure/market/session/news/schedule limits, stores every timestamped `risk_decision`, and publishes approval/rejection/limit/exposure events. An approved decision is an execution prerequisite for a later module, never an order.

# Universal Execution and Position Management Implementation Note

Module 9 introduces the first broker-interacting layer. `UniversalExecutionEngine` accepts only normalized `ExecutionRequest` objects containing accepted AI and approved risk decisions, validates broker/market/session/symbol/volume/price prerequisites, and invokes only the `BrokerAdapter` execution contract. It persists immutable execution, pending-order, and position lifecycle records; maintains account/symbol/strategy-scoped in-memory position state; and emits execution/order/position events. The MT5 adapter translates normalized order types at the MT5 gateway boundary. No strategy, AI, or risk module can submit an order directly.

# Trade Lifecycle Engine Implementation Note

Module 10 adds broker-neutral post-execution management. It evaluates existing positions through pure break-even, trailing, partial-close, scaling, and market/session monitor policies, then performs permitted modifications or closes only by calling the existing Universal Execution Engine, which in turn uses the Broker Adapter. Stops are only improved in the profitable direction, partial rules are idempotent, and scale-in/out decisions require enabled policy plus an approved RiskDecision. Lifecycle records are append-only `position_lifecycle` knowledge entries and lifecycle events are published through the Intelligence Core.

# Strategy Orchestration Engine Implementation Note

Module 11 adds the single coordination boundary for registered strategy evaluation. Strategy plugins remain isolated proposal producers and are ordered deterministically by priority. The orchestrator de-duplicates proposals, routes complete proposals through AI, Risk, and Execution in that order, records each outcome without allowing a single strategy failure to stop the cycle, emits orchestration events, and persists timestamped `strategy_orchestration` records. It performs no analysis, scoring, broker access, or lifecycle management.

# News Intelligence Engine Implementation Note

Module 12 adds a broker-independent News Intelligence Engine with replaceable providers, normalized immutable economic events, configurable currency-to-symbol mappings, impact-based blackout calculation, provider health, snapshot persistence, and event publication. It supplies `NewsSnapshot` context only; Strategy Orchestration and Risk may consume its `news_allowed` field but the engine never blocks, scores, executes, or manages a trade.

# Multi-Timeframe Confluence Engine Implementation Note

Module 13 adds a deterministic, context-only Multi-Timeframe Confluence Engine. It aggregates normalized structure states plus supplied market, news, support/resistance, premium/discount, and volatility context into immutable confluence snapshots. Independent component scores are averaged, persisted under `confluence_snapshot`, and published through the Intelligence Core. It has no strategy, AI approval, risk, broker, execution, or lifecycle authority.

# Telegram Command & Control Center Implementation Note

Module 14 adds a broker-neutral Telegram Control Center boundary with immutable command models, role-based authorization, deterministic command dispatch, Intelligence Core audit events, command-history persistence, and metrics. It has no Telegram network client yet: transport adapters can deliver commands into `TelegramControlEngine`. Handlers may use only public module interfaces; the control center never accesses MT5, brokers, or raw execution paths.

# Analytics and Performance Engine Implementation Note

Module 14 analytics adds a broker-neutral, read-only Analytics Engine. It aggregates normalized historical Knowledge Base records into immutable trade statistics, equity curves, grouped performance snapshots, analytics events, and append-only performance snapshots. It does not access MT5, broker adapters, market data, strategies, AI, Risk, Execution, or Lifecycle decisions.

# AI Learning and Dataset Management Engine Implementation Note

Module 15 adds a broker-neutral, historical-only dataset preparation foundation. It validates and de-duplicates immutable normalized dataset records, produces account-scoped dataset snapshots, registers model metadata and training configurations/results without running training, persists dataset/model/training history, and publishes dataset events. It has no model training, prediction, strategy, risk, execution, lifecycle, MT5, or broker capability.

# System Health Monitor Implementation Note

Module 16 adds a broker-neutral, platform-neutral Health Monitor and informational Recovery Coordinator. It accepts registered normalized checks, aggregates immutable health snapshots, persists health/recovery history, emits health and heartbeat events, and records metrics. Recovery recommendations are informational only: it performs no reconnect, restart, broker, MT5, execution, lifecycle, risk, AI, or strategy action.

# Recovery & Self-Healing Engine Implementation Note

Module 17 adds a public-interface-only Recovery Engine, deterministic retry policies, and a non-mutating Recovery Reconciler. Recovery handlers are injected public actions so future scheduler or Telegram callers invoke the same `recover()` API. The engine performs no MT5/broker access itself, trading, order/position mutation, or automatic reconciliation repair; it persists immutable recovery/reconciliation records and publishes recovery events.

# Runtime Scheduler & Automation Engine Implementation Note

Module 18 adds a deterministic, public-handler-only Runtime Scheduler. It registers configuration-shaped interval jobs, orders due work by priority, supports manual trigger/start/stop/pause/resume/retry/timeout behavior, persists immutable execution and snapshot records, and emits scheduler events. It performs no trading or broker work itself: handlers are injected public interfaces, enabling future scheduler and Telegram invocation without API changes.

# Application Bootstrap & Runtime Composition

Module 19 adds the dependency-injected Application Bootstrap composition root. It initializes supplied public components in declared order, starts/stops supplied public lifecycle methods, emits runtime events, creates immutable runtime snapshots, persists runtime history, and records startup/uptime metrics. It contains no broker implementation construction, MT5 access, trading, strategy, AI, risk, execution, or lifecycle decision logic.

# Runtime Service Registration & Default Scheduling

Module 20 adds immutable runtime profiles, service registrations, a deterministic registry, and a composer that maps injected public service handlers to RuntimeScheduler jobs. It performs registration only, never execution. Scheduler jobs retain priority, timeout, retry, and interval metadata while runtime components remain dependency-injected and broker/MT5/trading neutral.
