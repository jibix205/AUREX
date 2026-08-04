# AIC Developer Guide

## Environment

Install the project with:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,mt5]"
```

AIC uses `opencv-python-headless`, `numpy`, and `Pillow`. It does not call an AI API.

## Composition

`build_aic_runtime()` in `aurex.aic.runtime` receives the existing runtime root, dependency
container, validated profile, and logger. It reuses:

- `MT5MarketDataAdapter`
- `MarketStructureEngine.state`
- `KnowledgeBaseRepository`
- `EventBus`
- `MetricsRegistry`
- `RuntimeScheduler`
- `TelegramBotTransport`

## Extension Rules

- Add new observations as `VisionDetection` values; do not submit orders from AIC.
- Add persistent projections under an `aic_` knowledge category.
- Correlate files and records with the broker position/trade ID.
- Keep expensive work outside synchronous execution handlers.
- Add unit, integration, regression, and performance coverage.
- Preserve existing event names and public runtime contracts.

## Tests

```powershell
.\.venv\Scripts\python.exe -m compileall -q src
.\.venv\Scripts\ruff.exe check src\aurex\aic tests\unit\aic tests\regression tests\performance
.\.venv\Scripts\pytest.exe -q
```

The performance suite requires capture plus vision analysis to complete within five seconds on
the target development machine.

## Operational Metrics

Important metrics include:

```text
aic.chart.captured
aic.chart.capture_ms
aic.vision.analysis
aic.vision.analysis_ms
aic.confidence.score
aic.institutional.analysis
aic.learning.trade_stored
aic.replay.generated
aic.report.*
aic.self_improvement.review
```
