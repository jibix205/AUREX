"""Broker-backed crypto analysis using existing AUREX strategy and confluence engines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.confluence import MultiTimeframeConfluenceEngine
from aurex.core.contracts.strategy import StrategyContext
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.broker.mt5_market_data_adapter import MT5MarketDataAdapter
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.strategy_data import StrategyMarketDataProvider
from aurex.strategy_data.indicators import IndicatorCalculator
from aurex.strategy_data.price_action import PriceActionAnalyzer
from aurex.strategy_data.session.provider import SessionCalendar, StrategySessionProvider


@dataclass(frozen=True)
class CryptoAnalysis:
    symbol: str
    broker_symbol: str
    timeframe: Timeframe
    observed_at: datetime
    bid: Decimal
    ask: Decimal
    mid: Decimal
    spread: Decimal
    trend: str
    support: Decimal | None
    resistance: Decimal | None
    atr: Decimal | None
    rsi: Decimal | None
    ema_fast: Decimal | None
    ema_slow: Decimal | None
    confluence_score: float
    confluence: str
    timeframe_trends: tuple[str, ...]
    signals: tuple[str, ...]
    strategy_votes: tuple[str, ...]


class CryptoAnalyzer:
    """Resolve broker crypto instruments and analyze only current MT5 evidence."""

    ANALYSIS_TIMEFRAMES = (Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4)

    def __init__(self, container, profile_provider, plugin_registry, logger=None) -> None:
        self.container = container
        self.profile_provider = profile_provider
        self.plugin_registry = plugin_registry
        self.logger = logger
        self.confluence = MultiTimeframeConfluenceEngine(
            container.events, container.knowledge, container.metrics
        )
        self.price_action = PriceActionAnalyzer()
        self._symbols = None

    async def quote(self, requested: str):
        capability = await self._resolve(requested)
        await self._select(capability.broker_symbol)
        adapter = MT5MarketDataAdapter(
            self.container.mt5_gateway,
            {capability.canonical_symbol: capability.broker_symbol},
        )
        tick = await adapter.latest_tick(capability.canonical_symbol)
        if tick is None:
            raise LookupError(f"No current MT5 quote is available for {capability.broker_symbol}.")
        return capability, tick

    async def analyze(self, requested: str, timeframe: str = "M15") -> CryptoAnalysis:
        selected = Timeframe(timeframe)
        capability, tick = await self.quote(requested)
        symbol = capability.canonical_symbol
        self.container.market_cache.set_metadata(capability)
        self.container.market_cache.set_tick(tick)
        adapter = MT5MarketDataAdapter(
            self.container.mt5_gateway, {symbol: capability.broker_symbol}
        )
        timeframes = tuple(dict.fromkeys((*self.ANALYSIS_TIMEFRAMES, selected)))
        structures = {}
        candles_by_timeframe = {}
        for item in timeframes:
            candles = tuple(await adapter.historical_candles(symbol, item, 230))
            if len(candles) < 20:
                continue
            candles_by_timeframe[item] = candles
            existing = self.container.structure.state(symbol, item)
            cached = self.container.market_cache.candles(symbol, item)
            last_cached = cached[-1].open_time if cached else None
            for candle in candles:
                if last_cached is None or candle.open_time > last_cached:
                    self.container.market_cache.append_closed_candle(candle)
                if existing is None or candle.open_time > existing.updated_at:
                    try:
                        existing = await self.container.structure.process(
                            candle, self.profile_provider().account_id
                        )
                    except ValueError:
                        continue
            if existing is not None:
                structures[item.value] = existing
        selected_candles = candles_by_timeframe.get(selected)
        if not selected_candles:
            raise LookupError(
                f"MT5 returned insufficient {selected.value} history for {capability.broker_symbol}."
            )
        observed_at = tick.timestamp
        age = max(0.0, (datetime.now(UTC) - observed_at).total_seconds())
        market = MarketIntelligenceSnapshot(
            symbol=symbol,
            observed_at=observed_at,
            asset_class=capability.asset_class,
            market_available=True,
            session_open=True,
            continuous_market=True,
            health=MarketHealth.HEALTHY if age <= 300 else MarketHealth.STALE,
            activity=MarketActivity.ACTIVE,
            data_age_seconds=age,
            reason="Current MT5 broker quote.",
        )
        atr = IndicatorCalculator.atr(selected_candles, 14)
        closes = [candle.close for candle in selected_candles]
        rsi = IndicatorCalculator.rsi(closes, 14)
        ema_fast = IndicatorCalculator.ema(closes, 20)
        ema_slow = IndicatorCalculator.ema(closes, 50)
        volatility = min(1.0, float((atr or Decimal(0)) / tick.ask * Decimal(100)))
        confluence = await self.confluence.evaluate(
            structures,
            market,
            new_correlation_id(),
            self.profile_provider().account_id,
            volatility=volatility,
        )
        structure = structures.get(selected.value)
        action = self.price_action.analyze(selected_candles, structure)
        votes = await self._strategy_votes(symbol, market)
        signals = tuple(
            name
            for name, active in (
                ("BOS", action.bos), ("CHoCH", action.choch),
                ("liquidity sweep", action.liquidity_sweep), ("breakout", action.breakout),
                ("FVG", action.fair_value_gap is not None),
                ("order block", action.order_block is not None),
            )
            if active
        )
        timeframe_trends = tuple(
            f"{name}: {state.trend.value} ({state.confidence:.0%})"
            for name, state in structures.items()
        )
        return CryptoAnalysis(
            symbol=symbol,
            broker_symbol=capability.broker_symbol,
            timeframe=selected,
            observed_at=observed_at,
            bid=tick.bid,
            ask=tick.ask,
            mid=(tick.bid + tick.ask) / Decimal(2),
            spread=tick.spread,
            trend=structure.trend.value if structure else action.trend,
            support=action.support,
            resistance=action.resistance,
            atr=atr,
            rsi=rsi,
            ema_fast=ema_fast,
            ema_slow=ema_slow,
            confluence_score=confluence.overall_score,
            confluence=confluence.recommendation.value,
            timeframe_trends=timeframe_trends,
            signals=signals,
            strategy_votes=votes,
        )

    async def _strategy_votes(self, symbol, market) -> tuple[str, ...]:
        data = StrategyMarketDataProvider(
            self.container.market_cache,
            lambda _: market,
            lambda market_symbol, timeframe: self.container.structure.state(
                market_symbol, timeframe
            ),
            StrategySessionProvider(lambda _: market, SessionCalendar()),
        )
        context = StrategyContext(
            evaluation_time=datetime.now(UTC),
            profile_name=self.profile_provider().profile_name,
            enabled_symbols=[symbol],
            market_data=data,
        )
        votes = []
        for record in self.plugin_registry.enabled():
            try:
                proposals = await record.plugin.evaluate(context)
            except (KeyError, RuntimeError, TypeError, ValueError):
                continue
            for proposal in proposals:
                if proposal.symbol == symbol:
                    votes.append(
                        f"{proposal.strategy_id}: {proposal.direction.upper()} "
                        f"({proposal.confidence_hint:.0%})"
                    )
        return tuple(votes[:8])

    async def _resolve(self, requested: str):
        if self._symbols is None:
            report = await self.container.broker.inspect_capabilities()
            self._symbols = tuple(
                item for item in report.symbols if str(item.asset_class) == "crypto"
            )
        value = requested.upper().replace("/", "").replace("-", "").strip()
        aliases = {"BTC": "BTCUSDC", "BITCOIN": "BTCUSDC", "ETH": "ETHUSD", "ETHEREUM": "ETHUSD"}
        value = aliases.get(value, value)
        exact = next(
            (item for item in self._symbols if value in {item.canonical_symbol, item.broker_symbol.upper().removesuffix("M")}),
            None,
        )
        if exact is not None:
            return exact
        base = value.removesuffix("USDT").removesuffix("USDC").removesuffix("USD")
        matches = [item for item in self._symbols if item.canonical_symbol.startswith(base)]
        if len(matches) == 1:
            return matches[0]
        preferred = next((item for item in matches if item.canonical_symbol.endswith("USD")), None)
        if preferred is not None:
            return preferred
        offered = ", ".join(item.canonical_symbol for item in self._symbols[:20])
        raise LookupError(f"{requested} is not resolved by this MT5 broker. Available examples: {offered}.")

    async def _select(self, broker_symbol: str) -> None:
        selector = getattr(self.container.mt5_gateway, "select_symbol", None)
        if selector is not None and not selector(broker_symbol):
            raise LookupError(f"MT5 could not enable {broker_symbol} for market data.")
