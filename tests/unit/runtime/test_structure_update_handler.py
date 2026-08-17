import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from aurex.market import Candle, MarketCache, Timeframe
from aurex.runtime.handlers import StructureUpdateHandler


def candle(symbol, timeframe, opened_at, close):
    value = Decimal(str(close))
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=opened_at,
        open=value,
        high=value + Decimal(1),
        low=value - Decimal(1),
        close=value,
    )


class StructureEngine:
    def __init__(self):
        self.processed = []
        self.states = {}

    def state(self, symbol, timeframe):
        updated_at = self.states.get((symbol, timeframe))
        return SimpleNamespace(updated_at=updated_at) if updated_at else None

    async def process(self, item, account_id):
        self.processed.append((item, account_id))
        self.states[(item.symbol, item.timeframe.value)] = item.open_time


class HistoricalAdapter:
    def __init__(self, candles):
        self.candles = candles
        self.calls = 0

    async def historical_candles(self, symbol, timeframe, count):
        self.calls += 1
        return self.candles


def test_structure_handler_refreshes_closed_higher_timeframes_once():
    async def scenario():
        now = datetime(2026, 8, 4, tzinfo=UTC)
        cache = MarketCache()
        cache.append_closed_candle(candle("XAUUSDC", Timeframe.M1, now, 100))
        history = [
            candle("XAUUSDC", Timeframe.M15, now + timedelta(minutes=15 * index), 200 + index)
            for index in range(4)
        ]
        adapter = HistoricalAdapter(history)
        engine = StructureEngine()
        handler = StructureUpdateHandler(
            cache,
            engine,
            ("XAUUSDC",),
            (Timeframe.M1, Timeframe.M15),
            "account",
            adapter=adapter,
            historical_timeframes=(Timeframe.M15,),
            historical_refresh_seconds=60,
        )

        assert await handler() == 4
        assert adapter.calls == 1
        assert cache.candles("XAUUSDC", Timeframe.M15) == tuple(history[:-1])
        assert await handler() == 0
        assert adapter.calls == 1

    asyncio.run(scenario())


def test_market_cache_rejects_duplicate_and_out_of_order_candles():
    now = datetime(2026, 8, 4, tzinfo=UTC)
    cache = MarketCache()
    first = candle("BTCUSDC", Timeframe.M5, now, 100)
    newer = candle("BTCUSDC", Timeframe.M5, now + timedelta(minutes=5), 101)

    assert cache.append_closed_candle(first) is True
    assert cache.append_closed_candle(first) is False
    assert cache.append_closed_candle(newer) is True
    assert cache.append_closed_candle(first) is False
    assert cache.candles("BTCUSDC", Timeframe.M5) == (first, newer)
