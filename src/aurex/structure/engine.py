"""Completed-candle structural analysis only; no signal or execution behavior."""

from collections import defaultdict, deque
from datetime import datetime
from decimal import Decimal
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.market.models import Candle
from aurex.observability import MetricsRegistry
from aurex.structure.models import LiquidityArea, StructureState, Swing, SwingKind, SwingScope, TrendState


class MarketStructureEngine:
    """Transforms completed candles into confirmed, queryable structural observations."""

    def __init__(self, events: EventBus, knowledge: KnowledgeBaseRepository, metrics: MetricsRegistry,
                 pivot_window: int = 2, equality_tolerance: Decimal = Decimal("0.0001")) -> None:
        if pivot_window < 1:
            raise ValueError("pivot_window must be at least one.")
        self._events, self._knowledge, self._metrics = events, knowledge, metrics
        self._window, self._tolerance = pivot_window, equality_tolerance
        self._candles: dict[tuple[str, str], deque[Candle]] = defaultdict(lambda: deque(maxlen=500))
        self._states: dict[tuple[str, str], StructureState] = {}

    def state(self, symbol: str, timeframe: str) -> StructureState | None:
        """Return current structural state without recalculating candle history."""
        return self._states.get((symbol, timeframe))

    async def process(self, candle: Candle, account_id: str | None = None) -> StructureState:
        """Process exactly one completed candle and publish structural observations."""
        started, key = perf_counter(), (candle.symbol, candle.timeframe.value)
        series = self._candles[key]
        if series and candle.open_time <= series[-1].open_time:
            raise ValueError("Structure engine accepts strictly ordered completed candles only.")
        series.append(candle)
        previous = self._states.get(key) or StructureState(symbol=candle.symbol, timeframe=candle.timeframe, updated_at=candle.open_time)
        swings = self._confirm_pivot(series)
        state = previous
        for swing in swings:
            state = await self._apply_swing(state, swing, candle, account_id)
        state = await self._apply_breaks_and_range(state, candle, account_id)
        self._states[key] = state
        self._knowledge.upsert_knowledge("market_structure", f"{candle.symbol}:{candle.timeframe.value}",
            state.model_dump(mode="json"), candle.open_time, account_id)
        self._metrics.increment("structure.updates")
        self._metrics.gauge("structure.processing_ms", (perf_counter() - started) * 1000)
        await self._publish(EventType.STRUCTURE_UPDATED, candle, account_id, state.model_dump(mode="json"))
        return state

    def _confirm_pivot(self, series: deque[Candle]) -> list[Swing]:
        if len(series) < self._window * 2 + 1:
            return []
        values = list(series)
        center = values[-self._window - 1]
        surrounding = values[-(self._window * 2 + 1):]
        result: list[Swing] = []
        if all(center.high > item.high for item in surrounding if item is not center):
            result.append(Swing(kind=SwingKind.HIGH, scope=SwingScope.INTERNAL, price=center.high,
                                timestamp=center.open_time, label="swing_high"))
        if all(center.low < item.low for item in surrounding if item is not center):
            result.append(Swing(kind=SwingKind.LOW, scope=SwingScope.INTERNAL, price=center.low,
                                timestamp=center.open_time, label="swing_low"))
        return result

    async def _apply_swing(self, state: StructureState, swing: Swing, candle: Candle, account_id: str | None) -> StructureState:
        prior = state.last_swing_high if swing.kind is SwingKind.HIGH else state.last_swing_low
        external = prior is None or (swing.kind is SwingKind.HIGH and swing.price > prior.price) or (swing.kind is SwingKind.LOW and swing.price < prior.price)
        label = self._label(swing, prior)
        swing = swing.model_copy(update={"scope": SwingScope.EXTERNAL if external else SwingScope.INTERNAL, "label": label})
        highs = state.external_swings if swing.scope is SwingScope.EXTERNAL else state.internal_swings
        updated = state.model_copy(update={
            "last_swing_high": swing if swing.kind is SwingKind.HIGH else state.last_swing_high,
            "last_swing_low": swing if swing.kind is SwingKind.LOW else state.last_swing_low,
            "external_swings": (highs + (swing,))[-20:] if swing.scope is SwingScope.EXTERNAL else state.external_swings,
            "internal_swings": (highs + (swing,))[-20:] if swing.scope is SwingScope.INTERNAL else state.internal_swings,
            "updated_at": candle.open_time,
        })
        liquidity = self._liquidity(state, swing)
        updated = updated.model_copy(update={"liquidity": liquidity, "trend": self._trend(updated), "confidence": self._confidence(updated)})
        self._metrics.increment("structure.liquidity_updates")
        await self._publish(EventType.LIQUIDITY_UPDATED, candle, account_id, {"swing": swing.model_dump(mode="json"), "liquidity": [x.model_dump(mode="json") for x in liquidity]})
        if updated.trend is not state.trend:
            self._metrics.increment("structure.trend_transitions")
            await self._publish(EventType.STRUCTURE_CHANGED, candle, account_id, {"prior_trend": state.trend, "trend": updated.trend})
        return updated

    async def _apply_breaks_and_range(self, state: StructureState, candle: Candle, account_id: str | None) -> StructureState:
        break_type: EventType | None = None
        if state.last_swing_high and candle.close > state.last_swing_high.price:
            break_type = EventType.CHOCH_DETECTED if state.trend is TrendState.BEARISH else EventType.BOS_DETECTED
        elif state.last_swing_low and candle.close < state.last_swing_low.price:
            break_type = EventType.CHOCH_DETECTED if state.trend is TrendState.BULLISH else EventType.BOS_DETECTED
        if break_type:
            self._metrics.increment("structure.choch_detections" if break_type is EventType.CHOCH_DETECTED else "structure.bos_detections")
            await self._publish(break_type, candle, account_id, {"close": str(candle.close), "trend": state.trend})
        high, low = state.last_swing_high, state.last_swing_low
        if high and low:
            top, bottom = max(high.price, low.price), min(high.price, low.price)
            eq = (top + bottom) / Decimal("2")
            zone = "premium" if candle.close > eq else "discount" if candle.close < eq else "equilibrium"
            return state.model_copy(update={"dealing_range_high": top, "dealing_range_low": bottom, "equilibrium": eq, "price_zone": zone, "updated_at": candle.open_time})
        return state.model_copy(update={"updated_at": candle.open_time})

    def _liquidity(self, state: StructureState, swing: Swing) -> tuple[LiquidityArea, ...]:
        items = list(state.liquidity)
        items.append(LiquidityArea(kind=f"{swing.scope}_swing_{swing.kind}", price=swing.price, timestamp=swing.timestamp, scope=swing.scope))
        prior = state.last_swing_high if swing.kind is SwingKind.HIGH else state.last_swing_low
        if prior and prior.timestamp != swing.timestamp and abs(prior.price - swing.price) <= self._tolerance:
            items.append(LiquidityArea(kind="equal_high" if swing.kind is SwingKind.HIGH else "equal_low", price=swing.price, timestamp=swing.timestamp, scope=swing.scope))
        return tuple(items[-40:])

    @staticmethod
    def _label(swing: Swing, prior: Swing | None) -> str:
        if prior is None:
            return "swing_high" if swing.kind is SwingKind.HIGH else "swing_low"
        if swing.kind is SwingKind.HIGH:
            return "higher_high" if swing.price > prior.price else "lower_high"
        return "higher_low" if swing.price > prior.price else "lower_low"

    @staticmethod
    def _trend(state: StructureState) -> TrendState:
        highs, lows = state.last_swing_high, state.last_swing_low
        if not highs or not lows:
            return TrendState.NEUTRAL
        if highs.label == "higher_high" and lows.label == "higher_low":
            return TrendState.BULLISH
        if highs.label == "lower_high" and lows.label == "lower_low":
            return TrendState.BEARISH
        return TrendState.TRANSITION

    @staticmethod
    def _confidence(state: StructureState) -> float:
        return min(1.0, (len(state.internal_swings) + len(state.external_swings)) / 10)

    async def _publish(self, event_type: EventType, candle: Candle, account_id: str | None, payload: dict[str, object]) -> None:
        await self._events.publish(DomainEvent(event_id=new_correlation_id(), event_type=event_type, occurred_at=candle.open_time,
            correlation_id=new_correlation_id(), account_id=account_id, payload={"symbol": candle.symbol, "timeframe": candle.timeframe.value, **payload}))
