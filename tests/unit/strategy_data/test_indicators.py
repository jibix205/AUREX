from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aurex.market.models import Candle, Timeframe
from aurex.strategy_data import IndicatorCalculator, SpreadValidator


def candles():return [Candle(symbol='XAUUSDC',timeframe=Timeframe.M1,open_time=datetime(2026,1,1,tzinfo=UTC)+timedelta(minutes=i),open=Decimal(i+1),high=Decimal(i+2),low=Decimal(i+1),close=Decimal(i+2),volume=Decimal(1)) for i in range(20)]
def test_deterministic_indicators_and_spread():
 values=[c.close for c in candles()];assert IndicatorCalculator.ema(values,5)==IndicatorCalculator.ema(values,5);assert IndicatorCalculator.atr(candles(),5) is not None;assert IndicatorCalculator.rsi(values,5) is not None;assert SpreadValidator().allowed('XAUUSDC',Decimal(3),Decimal('.01'))
