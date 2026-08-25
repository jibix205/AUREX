from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import Candle, MarketIntelligenceSnapshot, Tick, Timeframe
from aurex.structure.models import StructureState


class TimeframeMarketSnapshot(BaseModel): model_config=ConfigDict(frozen=True);symbol:str;timeframe:Timeframe;candles:tuple[Candle,...];structure:StructureState|None=None
class StrategyMarketSnapshot(BaseModel): model_config=ConfigDict(frozen=True);symbol:str;tick:Tick|None;spread:Decimal|None;capabilities:SymbolCapabilities|None;status:MarketIntelligenceSnapshot|None;timeframes:tuple[TimeframeMarketSnapshot,...]
class PriceActionAnalysis(BaseModel): model_config=ConfigDict(frozen=True);trend:str;bos:bool=False;choch:bool=False;impulse:bool=False;pullback:bool=False;liquidity_sweep:bool=False;equal_highs:bool=False;equal_lows:bool=False;breakout:bool=False;range_bound:bool=False;support:Decimal|None=None;resistance:Decimal|None=None;premium_discount:str='unknown';order_block:tuple[Decimal,Decimal]|None=None;fair_value_gap:tuple[Decimal,Decimal]|None=None
