import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market import MarketCache, MarketDataEngine, Tick, Timeframe
from aurex.observability import MetricsRegistry


class FakeMarketGateway:
    def __init__(self, ticks: list[Tick]) -> None:
        self._ticks = ticks

    async def latest_ticks(self, symbols: list[str]) -> list[Tick]:
        return [tick for tick in self._ticks if tick.symbol in symbols]

    async def reconnect(self) -> None:
        return None


def test_market_engine_publishes_updates_candles_and_health(tmp_path: Path) -> None:
    async def scenario() -> None:
        database = SQLiteDatabase(tmp_path / "market.db")
        database.migrate()
        repository = KnowledgeBaseRepository(database)
        cache = MarketCache(candle_capacity=4)
        cache.set_metadata(SymbolCapabilities(canonical_symbol="BTCUSD", broker_symbol="BTCUSD.cash", asset_class=AssetClass.CRYPTO,
            continuous_market=True, trading_allowed=True))
        events: list[str] = []

        async def capture(event: object) -> None:
            events.append(str(getattr(event, "event_type")))

        bus = EventBus()
        bus.subscribe("*", capture)
        engine = MarketDataEngine(cache, bus, repository, MetricsRegistry(), (Timeframe.M1,), stale_after_seconds=5)
        now = datetime.now(UTC).replace(microsecond=0)
        gateway = FakeMarketGateway([
            Tick(symbol="BTCUSD", timestamp=now, bid=Decimal("100"), ask=Decimal("101"), volume=Decimal("1")),
            Tick(symbol="BTCUSD", timestamp=now + timedelta(seconds=61), bid=Decimal("102"), ask=Decimal("103"), volume=Decimal("1")),
        ])
        assert await engine.poll_once(gateway, ["BTCUSD"], "demo") == 2
        assert cache.latest_tick("BTCUSD") is not None
        assert len(cache.candles("BTCUSD", Timeframe.M1)) == 1
        assert "market.updated" in events
        assert "candle.completed" in events
        assert repository.get_knowledge("market_health", "BTCUSD", "demo") is not None
        assert await engine.ingest_tick(gateway._ticks[1], "demo") is False

    asyncio.run(scenario())


def test_market_engine_recovers_from_one_gateway_failure(tmp_path: Path) -> None:
    class RecoveringGateway(FakeMarketGateway):
        def __init__(self, ticks: list[Tick]) -> None:
            super().__init__(ticks)
            self.failed = False
            self.reconnects = 0

        async def latest_ticks(self, symbols: list[str]) -> list[Tick]:
            if not self.failed:
                self.failed = True
                raise ConnectionError("temporary")
            return await super().latest_ticks(symbols)

        async def reconnect(self) -> None:
            self.reconnects += 1

    async def scenario() -> None:
        database = SQLiteDatabase(tmp_path / "recovery.db")
        database.migrate()
        engine = MarketDataEngine(MarketCache(), EventBus(), KnowledgeBaseRepository(database), MetricsRegistry())
        gateway = RecoveringGateway([Tick(symbol="EURUSD", timestamp=datetime.now(UTC), bid=Decimal("1.1"), ask=Decimal("1.2"))])
        assert await engine.poll_with_recovery(gateway, ["EURUSD"], attempts=2, retry_delay_seconds=0) == 1
        assert gateway.reconnects == 1

    asyncio.run(scenario())
