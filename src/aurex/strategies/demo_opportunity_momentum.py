"""Demo-only opportunity strategy for validating the full live execution path."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator, SpreadValidator


@dataclass(frozen=True)
class DemoOpportunityMomentumConfiguration:
    atr_period: int = 14
    reward_risk: Decimal = Decimal("1.5")
    atr_stop_multiple: Decimal = Decimal("0.75")


class DemoOpportunityMomentumStrategy:
    strategy_id = "demo_opportunity_momentum"
    priority = 95
    name = "Demo Opportunity Momentum"
    version = "1.0.0"
    description = "Demo-only conservative momentum proposal generator for execution-path validation."
    manifest = PluginManifest(
        plugin_id=strategy_id,
        name=name,
        version=version,
        author="AUREX",
        description=description,
        compatible_runtime_versions=("1.0.0",),
        supported_symbols=("XAUUSDC", "BTCUSDC"),
        supported_timeframes=("M1",),
        supported_execution_modes=("demo",),
        enabled_by_default=False,
    )

    def __init__(self, market_data, configuration=DemoOpportunityMomentumConfiguration()):
        self.market_data, self.configuration = market_data, configuration

    async def initialize(self, configuration):
        return None

    async def shutdown(self):
        return None

    async def evaluate(self, context):
        provider = context.market_data or self.market_data
        proposals = []
        for symbol in context.enabled_symbols:
            if symbol not in self.manifest.supported_symbols:
                continue
            proposal = self._proposal(provider, symbol)
            if proposal:
                proposals.append(proposal)
        return proposals[:1]

    def _proposal(self, provider, symbol):
        tick = provider.latest_tick(symbol)
        caps = provider.symbol_capabilities(symbol)
        status = provider.market_status(symbol)
        if not tick or not caps or not status or not status.market_available:
            return None
        try:
            session = provider.session_snapshot(symbol)
        except RuntimeError:
            return None
        if not session.broker_session_open or session.rollover_active:
            return None
        if not SpreadValidator().allowed(symbol, tick.spread, caps.point):
            return None
        m1 = provider.candles(symbol, Timeframe.M1, 220)
        h1 = provider.candles(symbol, Timeframe.H1, 205)
        if len(m1) < 205 or len(h1) < 200:
            return None
        closes = [item.close for item in m1]
        ema20 = IndicatorCalculator.ema(closes, 20)
        ema50 = IndicatorCalculator.ema(closes, 50)
        ema200 = IndicatorCalculator.ema(closes, 200)
        h1ema = IndicatorCalculator.ema([item.close for item in h1], 200)
        atr = IndicatorCalculator.atr(m1, self.configuration.atr_period)
        rsi = IndicatorCalculator.rsi(closes, 14)
        if None in (ema20, ema50, ema200, h1ema, atr, rsi) or atr <= 0:
            return None
        price = (tick.bid + tick.ask) / Decimal("2")
        votes = (
            h1[-1].close >= h1ema,
            ema20 >= ema50,
            rsi >= 50,
        )
        direction = "BUY" if sum(votes) >= 2 else "SELL"
        point = caps.point or caps.tick_size or Decimal("0")
        broker_minimum = Decimal(caps.stops_level or 0) * point
        stop_distance = max(atr * self.configuration.atr_stop_multiple, broker_minimum + point * Decimal("20"), point * Decimal("100"))
        stop = price - stop_distance if direction == "BUY" else price + stop_distance
        target = price + stop_distance * self.configuration.reward_risk if direction == "BUY" else price - stop_distance * self.configuration.reward_risk
        return TradeProposal(
            strategy_id=self.strategy_id,
            symbol=symbol,
            direction=direction,
            rationale=f"{direction} demo opportunity momentum; full AUREX gates still apply.",
            confidence_hint=0.68,
            timestamp=datetime.now(UTC),
            timeframe="M1",
            entry_price=float(price),
            stop_loss=float(stop),
            take_profit=float(target),
            metadata={
                "demo_only": "true",
                "risk_reward": str(self.configuration.reward_risk),
                "atr": str(atr),
                "rsi": str(rsi),
                "ema20": str(ema20),
                "ema50": str(ema50),
                "ema200": str(ema200),
            },
        )
