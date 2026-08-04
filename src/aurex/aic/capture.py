"""Broker-neutral chart capture rendered from normalized AUREX candles."""

import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from time import perf_counter

from aurex.aic.models import ChartArtifact, ChartPhase
from aurex.aic.storage import AICStorage
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.market.models import Candle, Timeframe
from aurex.strategy_data.indicators import IndicatorCalculator


class ChartCaptureEngine:
    """Capture MT5-backed charts without owning broker or execution authority."""

    SUPPORTED_TIMEFRAMES = tuple(Timeframe)

    def __init__(
        self,
        storage: AICStorage,
        candle_provider: Callable[[str, Timeframe, int], Awaitable[Sequence[Candle]]],
        knowledge=None,
        metrics=None,
        logger: logging.Logger | None = None,
        width: int = 1280,
        height: int = 720,
    ) -> None:
        self.storage = storage
        self.candle_provider = candle_provider
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.capture")
        self.width, self.height = width, height

    async def capture(
        self,
        *,
        trade_id: str,
        account_id: str,
        broker: str,
        strategy: str,
        symbol: str,
        timeframe: Timeframe,
        phase: ChartPhase,
        candle_count: int = 180,
        captured_at: datetime | None = None,
    ) -> ChartArtifact:
        if timeframe not in self.SUPPORTED_TIMEFRAMES:
            raise ValueError(f"Unsupported chart timeframe: {timeframe}")
        started = perf_counter()
        now = captured_at or datetime.now(UTC)
        candles = tuple(await self.candle_provider(symbol, timeframe, candle_count))
        if not candles:
            raise ValueError(f"No candles available for {symbol} {timeframe}")
        path = self.storage.chart_path(
            captured_at=now,
            broker=broker,
            strategy=strategy,
            trade_id=trade_id,
            timeframe=timeframe.value,
            symbol=symbol,
            phase=phase,
        )
        self._render(candles, path, symbol, timeframe)
        artifact = ChartArtifact(
            artifact_id=new_correlation_id(),
            trade_id=trade_id,
            account_id=account_id,
            broker=broker,
            strategy=strategy,
            symbol=symbol,
            timeframe=timeframe,
            phase=phase,
            captured_at=now,
            path=path,
            candle_count=len(candles),
            width=self.width,
            height=self.height,
        )
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_chart",
                artifact.artifact_id,
                artifact.model_dump(mode="json"),
                now,
                account_id,
                artifact.artifact_id,
            )
        if self.metrics is not None:
            self.metrics.increment("aic.chart.captured")
            self.metrics.gauge("aic.chart.capture_ms", (perf_counter() - started) * 1000)
        self.logger.info("AIC chart captured: %s %s %s", symbol, timeframe, path)
        return artifact

    async def capture_set(self, **kwargs) -> tuple[ChartArtifact, ...]:
        artifacts = []
        for timeframe in self.SUPPORTED_TIMEFRAMES:
            artifacts.append(await self.capture(timeframe=timeframe, **kwargs))
        return tuple(artifacts)

    def _render(self, candles: Sequence[Candle], path, symbol: str, timeframe: Timeframe) -> None:
        from PIL import Image, ImageDraw

        image = Image.new("RGB", (self.width, self.height), "#101418")
        draw = ImageDraw.Draw(image)
        left, top, right, bottom = 74, 48, self.width - 24, self.height - 66
        prices = [float(value) for candle in candles for value in (candle.high, candle.low)]
        low, high = min(prices), max(prices)
        span = high - low or 1.0
        for index in range(6):
            y = top + (bottom - top) * index / 5
            draw.line((left, y, right, y), fill="#29323a", width=1)
            price = high - span * index / 5
            draw.text((8, y - 7), f"{price:.2f}", fill="#a8b3bd")
        step = (right - left) / max(1, len(candles))
        body_width = max(2, int(step * 0.58))
        for index, candle in enumerate(candles):
            x = left + (index + 0.5) * step
            y_high = top + (high - float(candle.high)) / span * (bottom - top)
            y_low = top + (high - float(candle.low)) / span * (bottom - top)
            y_open = top + (high - float(candle.open)) / span * (bottom - top)
            y_close = top + (high - float(candle.close)) / span * (bottom - top)
            color = "#22c55e" if candle.close >= candle.open else "#ef4444"
            draw.line((x, y_high, x, y_low), fill=color, width=1)
            draw.rectangle(
                (x - body_width / 2, min(y_open, y_close), x + body_width / 2, max(y_open, y_close) + 1),
                fill=color,
            )
        closes = [candle.close for candle in candles]
        for period, color in ((20, "#38bdf8"), (50, "#f59e0b"), (200, "#e879f9")):
            points = []
            for index in range(period - 1, len(closes)):
                ema = IndicatorCalculator.ema(closes[: index + 1], period)
                if ema is not None:
                    x = left + (index + 0.5) * step
                    y = top + (high - float(ema)) / span * (bottom - top)
                    points.append((x, y))
            if len(points) > 1:
                draw.line(points, fill=color, width=2)
        draw.text((left, 14), f"AUREX | {symbol} | {timeframe.value}", fill="#f4f7fa")
        draw.text((left, self.height - 42), "EMA20  EMA50  EMA200", fill="#a8b3bd")
        image.save(path, format="PNG", optimize=True)
