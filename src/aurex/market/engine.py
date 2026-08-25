"""Broker-independent Market Data Engine: validation, caching, events, and health."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.market.cache import MarketCache
from aurex.market.candles import CandleManager
from aurex.market.gateway import MarketDataGateway
from aurex.market.intelligence import MarketIntelligenceEngine
from aurex.market.models import MarketHealth, Tick, Timeframe
from aurex.market.validation import TickValidator
from aurex.observability import MetricsRegistry


class MarketDataEngine:
    """Single normalized market-information source; it makes no trading decisions."""

    def __init__(self, cache: MarketCache, event_bus: EventBus, knowledge_base: KnowledgeBaseRepository,
                 metrics: MetricsRegistry, timeframes: tuple[Timeframe, ...] = (Timeframe.M1, Timeframe.M5),
                 stale_after_seconds: float = 30.0) -> None:
        self._cache = cache
        self._events = event_bus
        self._knowledge = knowledge_base
        self._metrics = metrics
        self._validator = TickValidator()
        self._candles = CandleManager(timeframes)
        self._intelligence = MarketIntelligenceEngine(stale_after_seconds)
        self._last_health: dict[str, MarketHealth] = {}

    async def poll_once(self, gateway: MarketDataGateway, symbols: Sequence[str], account_id: str | None = None) -> int:
        """Collect one batch from any compatible broker/data-provider gateway."""
        started = perf_counter()
        try:
            ticks = await gateway.latest_ticks(symbols)
        except Exception:
            self._metrics.increment("market.reconnections_required")
            raise
        self._metrics.gauge("market.poll_latency_ms", (perf_counter() - started) * 1000)
        accepted = 0
        for tick in ticks:
            accepted += int(await self.ingest_tick(tick, account_id))
        return accepted

    async def run_live(self, gateway: MarketDataGateway, symbols: Sequence[str], stop_event: asyncio.Event,
                       account_id: str | None = None, poll_interval_seconds: float = 0.25) -> None:
        """Maintain a broker-independent live polling subscription until explicitly stopped."""
        while not stop_event.is_set():
            await self.poll_with_recovery(gateway, symbols, account_id)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=poll_interval_seconds)
            except TimeoutError:
                continue

    async def poll_with_recovery(self, gateway: MarketDataGateway, symbols: Sequence[str], account_id: str | None = None,
                                 attempts: int = 3, retry_delay_seconds: float = 1.0) -> int:
        """Poll with bounded automatic reconnection; failed recovery never emits invalid data."""
        for attempt in range(attempts):
            try:
                return await self.poll_once(gateway, symbols, account_id)
            except Exception:
                if attempt + 1 >= attempts:
                    raise
                self._metrics.increment("market.reconnection_count")
                await gateway.reconnect()
                await asyncio.sleep(retry_delay_seconds)
        raise RuntimeError("Unreachable recovery state")

    async def ingest_tick(self, tick: Tick, account_id: str | None = None) -> bool:
        """Validate a quote, cache it, construct candles, and publish lifecycle events."""
        previous = self._cache.latest_tick(tick.symbol)
        reason = self._validator.validate(tick, previous)
        if reason:
            self._metrics.increment(f"market.validation_failure.{reason}")
            return False
        self._cache.set_tick(tick)
        self._metrics.increment("market.ticks_accepted")
        self._metrics.gauge("market.cache_size", self._cache.size())
        await self._events.publish(self._event(EventType.MARKET_UPDATED, tick.timestamp, account_id, tick.symbol,
            {"bid": str(tick.bid), "ask": str(tick.ask), "spread": str(tick.spread), "volume": str(tick.volume)}))
        for candle in self._candles.ingest(tick):
            self._cache.append_closed_candle(candle)
            self._metrics.increment("market.candles_completed")
            await self._events.publish(self._event(EventType.CANDLE_COMPLETED, tick.timestamp, account_id, tick.symbol,
                candle.model_dump(mode="json")))
        for timeframe in Timeframe:
            current = self._candles.current(tick.symbol, timeframe)
            if current:
                self._cache.set_current_candle(current)
        await self.evaluate_health(tick.symbol, datetime.now(UTC), account_id)
        return True

    async def evaluate_health(self, symbol: str, now: datetime, account_id: str | None = None) -> MarketHealth:
        """Classify freshness/availability and persist meaningful health changes."""
        snapshot = self._intelligence.classify(symbol, now, self._cache.latest_tick(symbol), self._cache.metadata(symbol))
        prior = self._last_health.get(symbol)
        self._last_health[symbol] = snapshot.health
        if prior is not snapshot.health:
            event_type = EventType.MARKET_DATA_STALE if snapshot.health is MarketHealth.STALE else EventType.MARKET_HEALTH_CHANGED
            await self._events.publish(self._event(event_type, now, account_id, symbol, snapshot.model_dump(mode="json")))
            self._knowledge.upsert_knowledge("market_health", symbol, snapshot.model_dump(mode="json"), now, account_id)
        return snapshot.health

    @staticmethod
    def _event(event_type: EventType, occurred_at: datetime, account_id: str | None, symbol: str,
               payload: dict[str, object]) -> DomainEvent:
        return DomainEvent(event_id=new_correlation_id(), event_type=event_type, occurred_at=occurred_at,
            correlation_id=new_correlation_id(), account_id=account_id, payload={"symbol": symbol, **payload})
