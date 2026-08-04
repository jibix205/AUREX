# AIC Public API

## Capture

```python
artifact = await ChartCaptureEngine(...).capture(
    trade_id="123",
    account_id="account",
    broker="Broker",
    strategy="gold_trend",
    symbol="XAUUSDC",
    timeframe=Timeframe.M5,
    phase=ChartPhase.BEFORE,
)
```

`capture_set()` captures all supported timeframes.

## Vision and Analysis

```python
vision = VisionEngine(storage).analyze(artifact)
confidence = AICConfidenceEngine().calculate(vision=vision)
analysis = InstitutionalAnalysisEngine(...).analyze(
    trade_id="123",
    account_id="account",
    vision=vision,
    structure=structure_state,
)
```

## Learning and Memory

```python
learning.store(TradeIntelligenceRecord(...))
records = memory.search(
    MemoryQuery(symbol="XAUUSDC", outcome="win", minimum_confidence=70)
)
screenshots = memory.screenshots(trade_id="123")
```

## Patterns and Replay

```python
pattern = patterns.classify(vision, timeframe="M5")
statistics = patterns.statistics(account_id)
timeline = replay.build(record, lifecycle_records)
```

## Reporting and Improvement

```python
daily = reports.generate("daily", account_id)
all_periods = reports.generate_all(account_id)
review = improvement.analyze_day(account_id)
```

Supported report periods are `daily`, `weekly`, `monthly`, `quarterly`, and `yearly`.

## Telegram Media

```python
await transport.send_photo(
    chat_id,
    annotated_chart_path,
    caption="<b>AUREX Analysis</b>",
    parse_mode="HTML",
)
```

All AIC models are immutable Pydantic contracts defined in `aurex.aic.models`.
