"""Incremental OHLCV candle construction from validated ticks."""

from datetime import UTC, datetime
from decimal import Decimal

from aurex.market.models import Candle, Tick, Timeframe


class CandleManager:
    """Builds current and completed candles for configured timeframes."""

    def __init__(self, timeframes: tuple[Timeframe, ...]) -> None:
        self._timeframes = timeframes
        self._current: dict[tuple[str, Timeframe], Candle] = {}

    def ingest(self, tick: Tick) -> list[Candle]:
        """Update candles and return every candle completed by this tick."""
        completed: list[Candle] = []
        price = (tick.bid + tick.ask) / Decimal("2")
        for timeframe in self._timeframes:
            key = (tick.symbol, timeframe)
            open_time = self._floor(tick.timestamp, timeframe.seconds)
            current = self._current.get(key)
            if current is None:
                self._current[key] = self._new(tick.symbol, timeframe, open_time, price, tick.volume)
            elif current.open_time != open_time:
                completed.append(current)
                self._current[key] = self._new(tick.symbol, timeframe, open_time, price, tick.volume)
            else:
                self._current[key] = Candle(symbol=current.symbol, timeframe=current.timeframe, open_time=current.open_time,
                    open=current.open, high=max(current.high, price), low=min(current.low, price), close=price,
                    volume=current.volume + tick.volume)
        return completed

    def current(self, symbol: str, timeframe: Timeframe) -> Candle | None:
        return self._current.get((symbol, timeframe))

    @staticmethod
    def _floor(timestamp: datetime, seconds: int) -> datetime:
        instant = int(timestamp.timestamp())
        return datetime.fromtimestamp(instant - instant % seconds, tz=UTC)

    @staticmethod
    def _new(symbol: str, timeframe: Timeframe, open_time: datetime, price: Decimal, volume: Decimal) -> Candle:
        return Candle(symbol=symbol, timeframe=timeframe, open_time=open_time, open=price, high=price, low=price,
                      close=price, volume=volume)
