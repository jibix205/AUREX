"""Fast in-memory canonical market cache."""

from collections import defaultdict, deque

from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import Candle, Tick, Timeframe


class MarketCache:
    """Stores latest quotes and bounded candle history for fast read-only consumers."""

    def __init__(self, candle_capacity: int = 2_000) -> None:
        self._ticks: dict[str, Tick] = {}
        self._current: dict[tuple[str, Timeframe], Candle] = {}
        self._history: dict[tuple[str, Timeframe], deque[Candle]] = defaultdict(lambda: deque(maxlen=candle_capacity))
        self._metadata: dict[str, SymbolCapabilities] = {}

    def set_metadata(self, capability: SymbolCapabilities) -> None:
        self._metadata[capability.canonical_symbol] = capability

    def metadata(self, symbol: str) -> SymbolCapabilities | None:
        return self._metadata.get(symbol)

    def set_tick(self, tick: Tick) -> None:
        self._ticks[tick.symbol] = tick

    def latest_tick(self, symbol: str) -> Tick | None:
        return self._ticks.get(symbol)

    def set_current_candle(self, candle: Candle) -> None:
        self._current[(candle.symbol, candle.timeframe)] = candle

    def current_candle(self, symbol: str, timeframe: Timeframe) -> Candle | None:
        return self._current.get((symbol, timeframe))

    def append_closed_candle(self, candle: Candle) -> bool:
        """Append one completed candle while preserving ordered, unique history."""
        history = self._history[(candle.symbol, candle.timeframe)]
        if history:
            if candle.open_time < history[-1].open_time:
                return False
            if candle.open_time == history[-1].open_time:
                if candle == history[-1]:
                    return False
                history[-1] = candle
                return False
        history.append(candle)
        return True

    def candles(self, symbol: str, timeframe: Timeframe, limit: int | None = None) -> tuple[Candle, ...]:
        values = tuple(self._history[(symbol, timeframe)])
        return values if limit is None else values[-limit:]

    def size(self) -> int:
        return len(self._ticks) + len(self._current) + sum(len(items) for items in self._history.values())
