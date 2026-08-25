"""No-argument strategy plugin entry points for package discovery."""

from aurex.strategies import (
    BOSMarketStructure,
    BTCMomentumStrategy,
    CHOCHContinuation,
    DemoOpportunityMomentumStrategy,
    EMAPullbackScalper,
    EMATrendContinuation,
    FairValueGapStrategy,
    GoldTrendStrategy,
    LiquiditySweepStrategy,
    LondonSessionMomentum,
    NewYorkSessionMomentum,
    OrderBlockStrategy,
    RangeReversalStrategy,
    VolatilityBreakoutStrategy,
)


class EntryPointMarketDataProvider:
    """Placeholder provider; runtime StrategyContext supplies real market data."""

    def latest_tick(self, symbol):
        return None

    def symbol_capabilities(self, symbol):
        return None

    def market_status(self, symbol):
        return None

    def session_snapshot(self, symbol):
        raise RuntimeError("Runtime market data provider is required.")

    def candles(self, symbol, timeframe, limit):
        return ()

    def market_structure(self, symbol, timeframe):
        return None


class EMATrendContinuationPlugin(EMATrendContinuation):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class EMAPullbackScalperPlugin(EMAPullbackScalper):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class BOSMarketStructurePlugin(BOSMarketStructure):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class LiquiditySweepStrategyPlugin(LiquiditySweepStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class OrderBlockStrategyPlugin(OrderBlockStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class FairValueGapStrategyPlugin(FairValueGapStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class CHOCHContinuationPlugin(CHOCHContinuation):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class LondonSessionMomentumPlugin(LondonSessionMomentum):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class NewYorkSessionMomentumPlugin(NewYorkSessionMomentum):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class GoldTrendStrategyPlugin(GoldTrendStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class BTCMomentumStrategyPlugin(BTCMomentumStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class DemoOpportunityMomentumStrategyPlugin(DemoOpportunityMomentumStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class VolatilityBreakoutStrategyPlugin(VolatilityBreakoutStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())


class RangeReversalStrategyPlugin(RangeReversalStrategy):
    def __init__(self) -> None:
        super().__init__(EntryPointMarketDataProvider())
