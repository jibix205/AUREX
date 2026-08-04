import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from aurex.aic.crypto import CryptoAnalyzer
from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market import MarketCache
from aurex.market.models import Timeframe
from aurex.structure.models import StructureState, TrendState


class Gateway:
    def __init__(self):
        self.selected = []

    def select_symbol(self, symbol):
        self.selected.append(symbol)
        return True

    def market_tick(self, symbol):
        return {"time": int(datetime.now(UTC).timestamp()), "bid": 2000, "ask": 2002, "volume": 5}

    def market_rates(self, symbol, timeframe, count):
        start = datetime.now(UTC) - timedelta(minutes=count)
        return [
            {"time": int((start + timedelta(minutes=i)).timestamp()), "open": 1900 + i,
             "high": 1902 + i, "low": 1898 + i, "close": 1901 + i, "tick_volume": 10}
            for i in range(count)
        ]


class Knowledge:
    def upsert_knowledge(self, *args, **kwargs):
        pass


class Events:
    async def publish(self, event):
        pass


class Metrics:
    def increment(self, *args):
        pass

    def gauge(self, *args):
        pass


class Structure:
    def state(self, symbol, timeframe):
        return StructureState(
            symbol=symbol, timeframe=Timeframe(str(timeframe)), updated_at=datetime.now(UTC),
            trend=TrendState.BULLISH, confidence=.8,
        )

    async def process(self, candle, account_id=None):
        return self.state(candle.symbol, candle.timeframe)


def test_crypto_analyzer_uses_broker_quote_candles_strategy_and_confluence():
    async def run():
        capability = SymbolCapabilities(
            canonical_symbol="ETHUSD", broker_symbol="ETHUSDm", asset_class=AssetClass.CRYPTO,
            digits=2, point=Decimal(".01"), tick_size=Decimal(".01"), tick_value=Decimal("1"),
            min_volume=Decimal(".01"), max_volume=Decimal("100"), volume_step=Decimal(".01"),
            trading_allowed=True, continuous_market=True,
        )
        container = SimpleNamespace(
            broker=SimpleNamespace(inspect_capabilities=lambda: asyncio.sleep(0, result=SimpleNamespace(symbols=(capability,)))),
            mt5_gateway=Gateway(), market_cache=MarketCache(), structure=Structure(),
            events=Events(), knowledge=Knowledge(), metrics=Metrics(),
        )
        plugins = SimpleNamespace(enabled=lambda: ())
        profile = lambda: SimpleNamespace(account_id="demo", profile_name="demo")
        analyzer = CryptoAnalyzer(container, profile, plugins)
        result = await analyzer.analyze("ETH", "M5")
        assert result.broker_symbol == "ETHUSDm"
        assert result.bid == 2000 and result.ask == 2002 and result.mid == 2001
        assert result.confluence_score > 0
        assert result.trend == "bullish"
        assert container.mt5_gateway.selected == ["ETHUSDm"]

    asyncio.run(run())
