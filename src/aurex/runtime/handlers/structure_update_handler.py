"""Keeps strategy structure synchronized with completed broker candles."""

from time import monotonic


class StructureUpdateHandler:
    def __init__(
        self,
        cache,
        engine,
        symbols,
        timeframes,
        account_id,
        adapter=None,
        historical_timeframes=(),
        historical_refresh_seconds=15.0,
    ):
        self.cache = cache
        self.engine = engine
        self.symbols = tuple(symbols)
        self.timeframes = tuple(timeframes)
        self.account_id = account_id
        self.adapter = adapter
        self.historical_timeframes = tuple(historical_timeframes)
        self.historical_refresh_seconds = historical_refresh_seconds
        self._next_historical_refresh = 0.0

    async def __call__(self):
        if self.adapter is not None and monotonic() >= self._next_historical_refresh:
            await self._refresh_historical_candles()
            self._next_historical_refresh = monotonic() + self.historical_refresh_seconds

        updates = 0
        for symbol in self.symbols:
            for timeframe in self.timeframes:
                state = self.engine.state(symbol, timeframe.value)
                last_processed = state.updated_at if state is not None else None
                for candle in self.cache.candles(symbol, timeframe, 12):
                    if last_processed is not None and candle.open_time <= last_processed:
                        continue
                    await self.engine.process(candle, self.account_id)
                    last_processed = candle.open_time
                    updates += 1
        return updates

    async def _refresh_historical_candles(self):
        for symbol in self.symbols:
            for timeframe in self.historical_timeframes:
                candles = tuple(await self.adapter.historical_candles(symbol, timeframe, 4))
                # MT5 position zero is the forming candle; strategy history is closed bars only.
                for candle in candles[:-1]:
                    self.cache.append_closed_candle(candle)
