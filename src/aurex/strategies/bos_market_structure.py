"""Deterministic high-quality break-of-structure continuation plugin."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import (
 IndicatorCalculator,
 PriceActionAnalyzer,
 SessionValidator,
 SpreadValidator,
)


@dataclass(frozen=True)
class BOSConfiguration:
 atr_period:int=14;minimum_atr:Decimal=Decimal('0.01');reward_risk:Decimal=Decimal(2);minimum_bos_atr:Decimal=Decimal('0.5')
class BOSMarketStructure:
 strategy_id='bos_market_structure';priority=25;name='Market Structure Break';version='1.0.0';description='Continuation after confirmed M15 BOS with M5 confirmation.'
 manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M5',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
 def __init__(self,market_data,configuration=BOSConfiguration()):self.market_data,self.configuration=market_data,configuration
 async def initialize(self,configuration):return None
 async def shutdown(self):return None
 async def evaluate(self,context):
  p=context.market_data or self.market_data
  return [x for s in context.enabled_symbols if s in self.manifest.supported_symbols for x in [self._proposal(p,s)] if x]
 def _proposal(self,p,symbol):
  status=p.market_status(symbol);caps=p.symbol_capabilities(symbol);tick=p.latest_tick(symbol)
  if not status or not caps or not tick or not SessionValidator().allowed(symbol,status) or not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
  m5=p.candles(symbol,Timeframe.M5,220);h1=p.candles(symbol,Timeframe.H1,205);structure=p.market_structure(symbol,Timeframe.M15)
  if len(m5)<205 or len(h1)<200 or not structure:return None
  closes=[x.close for x in m5];ema20=IndicatorCalculator.ema(closes,20);ema50=IndicatorCalculator.ema(closes,50);ema200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(m5,self.configuration.atr_period);bias=IndicatorCalculator.ema([x.close for x in h1],200)
  if None in (ema20,ema50,ema200,atr,bias) or atr<self.configuration.minimum_atr:return None
  analysis=PriceActionAnalyzer().analyze(m5,structure);last,prior=m5[-1],m5[-2];price=(tick.bid+tick.ask)/Decimal(2);trend=str(structure.trend)
  bos_strength=abs(last.close-prior.close)/atr
  buy=trend=='bullish' and h1[-1].close>bias and ema20>ema50>ema200 and analysis.bos and analysis.impulse and bos_strength>=self.configuration.minimum_bos_atr and prior.low<last.low and last.close>last.open and not analysis.choch
  sell=trend=='bearish' and h1[-1].close<bias and ema20<ema50<ema200 and analysis.bos and analysis.impulse and bos_strength>=self.configuration.minimum_bos_atr and prior.high>last.high and last.close<last.open and not analysis.choch
  if not buy and not sell:return None
  direction='BUY' if buy else 'SELL';swing=min(x.low for x in m5[-5:]) if buy else max(x.high for x in m5[-5:]);atr_stop=price-atr if buy else price+atr;stop=min(swing,atr_stop) if buy else max(swing,atr_stop);risk=abs(price-stop)
  if risk<=0:return None
  target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300 if symbol=='XAUUSDC' else 1500)));confidence=max(Decimal(0),min(Decimal(100),(Decimal(1)+min(Decimal(1),bos_strength)+spread_score+Decimal(1))*Decimal(25)))
  # Limit-entry: place a pullback limit order at the 50% retracement of the impulse candle
  # instead of chasing the market at candle-close confirmation. This improves fill price.
  entry_type='limit';limit_price=price-(price-prior.low)*Decimal('0.5') if buy else price+(prior.high-price)*Decimal('0.5')
  # Only use limit if it is actually better than market (pullback exists)
  if (buy and limit_price>=price) or (not buy and limit_price<=price):entry_type='market';limit_price=price
  return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'Confirmed {direction} BOS continuation with M15 {trend} structure.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M5',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'spread':str(tick.spread),'ema20':str(ema20),'ema50':str(ema50),'ema200':str(ema200),'trend':trend,'bos':str(analysis.bos),'structure_summary':str(structure.trend),'entry_type':entry_type,'limit_price':str(limit_price)})
