# AUREX Intelligence Core Architecture

## Purpose

AUREX Intelligence Core (AIC) is an additive intelligence subsystem. It observes normalized
market data and immutable runtime events. It has no order placement, position modification,
risk approval, or strategy enablement authority.

## Data Flow

```text
MT5 Gateway -> MT5MarketDataAdapter -> ChartCaptureEngine -> PNG artifact
                                                        -> VisionEngine
Runtime events -> AICRuntime --------------------------> TradeLearningEngine
Structure state + vision -> InstitutionalAnalysisEngine -> Confidence
Trade memory -> PatternDatabase / Replay / Reports / Self Improvement
Stored intelligence -> existing Telegram control center
```

## Module Map

1. `capture.py`: M1, M5, M15, M30, H1, H4, and D1 chart capture before, during, after,
   manually, or on a schedule.
2. `vision.py`: OpenCV, NumPy, and Pillow analysis with no external AI API.
3. `institutional.py`: vision and existing AUREX structure/risk fusion.
4. `learning.py`: permanent normalized trade records.
5. `patterns.py`: classification and performance statistics.
6. `memory.py`: symbol, outcome, session, strategy, pattern, confidence, and chart search.
7. `confidence.py`: explainable weighted 0-100 confidence.
8. `replay.py`: before-entry, entry, lifecycle, and exit timelines.
9. `reporting.py`: daily, weekly, monthly, quarterly, and yearly reports.
10. `telegram.py`: HTML cards, pagination, chart media, memory, patterns, replay, and reports.
11. `self_improvement.py`: evidence-only daily review and recommendations.
12. `storage.py`: deterministic AIC artifact hierarchy.
13. Tests: unit, integration, regression, and performance suites.
14. Documentation: architecture, developer, user, and public API guides.

## Runtime Isolation

AIC subscribers schedule background work and return immediately. Execution does not wait for
chart rendering or computer vision. Subscriber failures are logged and isolated by the existing
EventBus. AIC recommendations never mutate runtime profiles or risk policies automatically.

## Storage

Artifacts live under `data/aic/`:

```text
charts/{before,during,after}/date/broker/strategy/trade/timeframe/symbol/
analysis/
reports/
memory/
patterns/
replays/
```

Structured projections use existing SQLite knowledge categories prefixed with `aic_`.

## Backward Compatibility

Existing strategy, AI, risk, execution, lifecycle, MT5, scheduler, Telegram, event, and knowledge
interfaces are preserved. Event payload additions are optional fields. Telegram transport additions
are backward-compatible optional parameters and media methods.
