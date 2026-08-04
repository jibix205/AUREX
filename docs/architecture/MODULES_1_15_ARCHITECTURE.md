# AUREX AI Trading System — Architecture and Dependency Graph (Modules 1–15)

## 1. System Architecture

```text
                                  ┌──────────────────────────────────────────┐
                                  │          External / Operator Layer       │
                                  │  Telegram Transport (future adapter)     │
                                  └────────────────────┬─────────────────────┘
                                                       │
                         ┌─────────────────────────────▼──────────────────────────────┐
                         │ Module 14: Telegram Command & Control Center                │
                         │ Authorization • Dispatcher • Public API-only handlers       │
                         └─────────────────────────────┬──────────────────────────────┘
                                                       │
┌──────────────────────────────────────────────────────▼──────────────────────────────────────────────────┐
│                         Module 3: Intelligence Core                                                     │
│  Event Bus • Domain Events • Correlation IDs • Knowledge Base • Structured Logs • Metrics               │
└───────┬──────────────┬───────────────┬──────────────────┬───────────────────┬───────────────────────────┘
        │              │               │                  │                   │
        │              │               │                  │                   │
┌───────▼──────┐ ┌─────▼────────┐ ┌───▼───────────┐ ┌────▼────────────┐ ┌───▼────────────────────┐
│ Module 4     │ │ Module 5     │ │ Module 6      │ │ Module 12       │ │ Module 13              │
│ Broker Layer │ │ Market Data  │ │ Market        │ │ News            │ │ Multi-Timeframe        │
│ MT5 Adapter  │ │ Cache/Candle │ │ Structure     │ │ Intelligence    │ │ Confluence             │
│ Symbols      │ │ Intelligence │ │ Liquidity     │ │ Snapshots       │ │ Snapshots              │
└───────┬──────┘ └─────┬────────┘ └───┬───────────┘ └────┬────────────┘ └───┬────────────────────┘
        │              │              │                  │                  │
        │              └──────────────┴──────────┬───────┴──────────────────┘
        │                                         │
        │                         ┌───────────────▼────────────────┐
        │                         │ Module 11: Strategy             │
        │                         │ Orchestration Engine            │
        │                         │ Registry • Scheduling • Routing │
        │                         └───────────────┬────────────────┘
        │                                         │ TradeProposal
        │                         ┌───────────────▼────────────────┐
        │                         │ Module 7: AI Decision Engine   │
        │                         │ Deterministic, Explainable AI   │
        │                         └───────────────┬────────────────┘
        │                                         │ DecisionScores
        │                         ┌───────────────▼────────────────┐
        │                         │ Module 8: Institutional Risk   │
        │                         │ Risk Policy • Sizing • Exposure│
        │                         └───────────────┬────────────────┘
        │                                         │ Approved RiskDecision only
        │                         ┌───────────────▼────────────────┐
        │                         │ Module 9: Universal Execution  │
        └────────────────────────►│ Engine • Position Manager       │
                                  └───────────────┬────────────────┘
                                                  │ BrokerAdapter only
                                  ┌───────────────▼────────────────┐
                                  │ Module 10: Trade Lifecycle     │
                                  │ Break-even • Trail • Partial   │
                                  └────────────────────────────────┘

                                  ┌────────────────────────────────┐
                                  │ Module 14: Analytics            │
                                  │ Read-only Performance Engine    │
                                  └───────────────┬────────────────┘
                                                  │ historical records only
                                  ┌───────────────▼────────────────┐
                                  │ Module 15: AI Learning         │
                                  │ Dataset / Model Registry only   │
                                  └────────────────────────────────┘
```

> Note: There are two completed components labelled Module 14 in the current project history: **Telegram Command & Control Center** and **Analytics & Performance Engine**. They are separate peer modules and remain isolated by public interfaces.

## 2. Module Dependency Graph

```text
M1  Project Foundation
│   Config • typed models • UTC • identifiers • exceptions
├──────────────────────────────────────────────────────────────────────────────┐
M2  Configuration Profiles                                                      │
├──► M3 Intelligence Core / Knowledge Base / Observability                      │
│       │                                                                        │
│       ├──► M4 Broker Plugin Foundation / MT5 Adapter / Symbol Engine          │
│       │       └──► M9 Execution Engine                                        │
│       │                                                                        │
│       ├──► M5 Market Data / Cache / Candles / Market Health                   │
│       │       └──► M6 Market Structure                                        │
│       │               └──► M13 Multi-Timeframe Confluence                     │
│       │                                                                        │
│       ├──► M12 News Intelligence ──────────────────────────────► M13          │
│       │                                                                        │
│       ├──► M11 Strategy Orchestration                                         │
│       │       ├── consumes M5/M6/M12/M13 context                               │
│       │       ├──► M7 AI Decision Engine                                      │
│       │       ├──► M8 Institutional Risk Engine                               │
│       │       └──► M9 Universal Execution Engine                              │
│       │               └──► M10 Trade Lifecycle Engine                         │
│       │                                                                        │
│       ├──► M14 Telegram Command & Control Center                              │
│       │       └── public interfaces only; no broker/MT5 access                │
│       │                                                                        │
│       └──► M14 Analytics & Performance Engine                                 │
│               └── reads historical Knowledge Base records                     │
│                       └──► M15 AI Learning & Dataset Management               │
│                               └── prepares datasets only                       │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 3. Runtime Trading Pipeline

```text
Completed Candles / Ticks
        │
        ▼
Market Data (M5) ──► Market Structure (M6) ──► Confluence (M13)
        │                       │                        │
        └──────────► News Context (M12) ◄───────────────┘
                                │
                                ▼
                   Registered Strategy Plugins
                                │
                                ▼
                 Strategy Orchestrator (M11)
                                │
                                ▼
                      AI Decision Engine (M7)
                                │ accepted only
                                ▼
                  Institutional Risk Engine (M8)
                                │ approved only
                                ▼
                  Universal Execution Engine (M9)
                                │
                                ▼
                  Trade Lifecycle Engine (M10)
                                │
                                ▼
                     Broker Adapter / MT5 (M4)
```

## 4. Historical Intelligence Pipeline

```text
Execution / Position / Lifecycle / Orchestration / Risk / AI History
                                │
                                ▼
                  Knowledge Base (M3, SQLite initially)
                         │                    │
                         ▼                    ▼
          Analytics & Performance (M14)   AI Learning (M15)
                         │                    │
                         └────────────► Prepared training datasets
```

## 5. Architectural Enforcement Boundaries

| Boundary | Enforcement |
|---|---|
| Strategy → Broker | Prohibited. Strategies emit `TradeProposal` only. |
| AI → Execution | Prohibited. AI returns `DecisionScores` only. |
| Risk → Broker | Prohibited. Risk returns `RiskDecision` only. |
| Execution → Broker | Allowed only through `BrokerAdapter`. |
| Lifecycle → Broker | Indirect only, through `UniversalExecutionEngine`. |
| Telegram → MT5/Broker | Prohibited. Telegram routes through public module interfaces. |
| Analytics → Live Trading | Prohibited. Read-only Knowledge Base aggregation. |
| AI Learning → Live Trading | Prohibited. Historical dataset preparation only. |
| Module communication | Events through Intelligence Core where asynchronous decoupling is appropriate. |

## 6. Persistent Knowledge Categories

```text
broker_capability_report    market_health              market_structure
ai_decision                 risk_decision              execution_history
position_history            order_history              position_lifecycle
strategy_orchestration      news_snapshot              confluence_snapshot
telegram_history            performance_snapshot       ai_dataset
model_registry              training_history           evaluation_history (reserved)
```
