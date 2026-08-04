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
        swing = swing.model_copy(update={"scope": SwingScope.EXTERNAL if external else SwingScope.INTERN…26626 tokens truncated…    lines = [f"<b>{html.escape(title)}</b>", ""]
        for record in records[:8]: lines.append(f"<b>{html.escape(record.symbol)} | {html.escape(record.outcome.upper())}</b>\n{html.escape(record.strategy)} | Confidence {record.confidence:.0f}% | P/L {html.escape(str(record.profit))}")
        return "\n\n".join(lines)

    @staticmethod
    def _report(report, title):
        if report is None: return UNAVAILABLE
        return AurexResponseComposer.mapping(title, {"Period": report.period.title(), "Trades": report.trades, "Wins": report.wins, "Losses": report.losses, "Net P/L": report.net_profit, "Win Rate": f"{report.win_rate:.1%}", "Maximum Drawdown": report.maximum_drawdown})

    @staticmethod
    def _summary(records):
        if not records: return "No completed evidence"
        completed = [x for x in records if x.outcome != "open"]
        return f"{len(completed)} trades | P/L {sum((x.profit for x in completed), start=0)}"

    @staticmethod
    def _crypto(result):
        values = (
            ("Market", f"{result.symbol} ({result.broker_symbol}) {result.timeframe.value}"),
            ("Quote time", result.observed_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
            ("Bid / Ask", f"{result.bid} / {result.ask}"),
            ("Mid price", result.mid),
            ("Spread", result.spread),
            ("Trend", result.trend.title()),
            ("Confluence", f"{result.confluence.title()} ({result.confluence_score:.0%})"),
            ("Support / Resistance", f"{result.support or '-'} / {result.resistance or '-'}"),
            ("ATR / RSI", f"{result.atr or '-'} / {f'{result.rsi:.1f}' if result.rsi is not None else '-'}"),
            ("EMA 20 / 50", f"{result.ema_fast or '-'} / {result.ema_slow or '-'}"),
        )
        lines = ["<b>AUREX | Crypto Analyzer</b>", ""]
        lines.extend(
            f"<b>{html.escape(label)}:</b> {html.escape(str(value))}" for label, value in values
        )
        lines.extend(("", "<b>Multi-timeframe structure</b>"))
        lines.extend(f"- {html.escape(item)}" for item in result.timeframe_trends or ("Unavailable",))
        lines.extend(("", "<b>Detected structure</b>"))
        lines.append(html.escape(", ".join(result.signals) or "No confirmed trigger"))
        lines.extend(("", "<b>Strategy engine votes</b>"))
        lines.extend(f"- {html.escape(item)}" for item in result.strategy_votes or ("No strategy proposal",))
        lines.extend(("", "<i>Price is the current MT5 broker quote, not a Gemini estimate.</i>"))
        return "\n".join(lines)


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", text.lower()).strip()


def word_match(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None
