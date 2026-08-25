"""Deterministic CHOCH continuation strategy using normalized structure context."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator, SessionValidator, SpreadValidator


@dataclass(frozen=True)
class CHOCHConfiguration:
 atr_period:int=14;minimum_atr:Decimal=Decimal('0.01');reward_risk:Decimal=Decimal(2)
class CHOCHContinuation:
 strategy_id='choch_continuation';priority=45;name='CHOCH Continuation';version='1.0.0';description='Continuation after M15 change-of-character confirmation.'
 manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M5',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
 def __init__(self,market_data,configuration=CHOCHConfiguration()):self.market_data,self.configuration=market_data,configuration
 async def initialize(self,configuration):return None
 async def shutdown(self):return None
 async def evaluate(self,context):
  p=context.market_data or self.market_data;return [x for s in context.enabled_symbols if s in self.manifest.supported_symbols for x in [self._proposal(p,s)] if x]
 def _proposal(self,p,symbol):
  tick=p.latest_tick(symbol);caps=p.symbol_capabilities(symbol);status=p.market_status(symbol)
  if not tick or not caps or not status or not SessionValidator().allowed(symbol,status) or not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
  m5=p.candles(symbol,Timeframe.M5,220);h1=p.candles(symbol,Timeframe.H1,205);structure=p.market_structure(symbol,Timeframe.M15)
  if len(m5)<205 or len(h1)<200 or not structure:return None
  closes=[x.close for x in m5];e20=IndicatorCalculator.ema(closes,20);e50=IndicatorCalculator.ema(closes,50);e200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(m5,self.configuration.atr_period);rsi=IndicatorCalculator.rsi(closes,14);bias=IndicatorCalculator.ema([x.close for x in h1],200)
  if None in (e20,e50,e200,atr,rsi,bias) or atr<self.configuration.minimum_atr:return None
  last,prior=m5[-1],m5[-2];price=(tick.bid+tick.ask)/Decimal(2);trend=str(structure.trend)
  # Structure transition to the confirmed direction plus invalidation of prior opposite candle.
  buy=trend=='bullish' and h1[-1].close>bias and e20>e50>e200 and last.close>prior.high and last.close>last.open and prior.low<last.low and rsi>50
  sell=trend=='bearish' and h1[-1].close<bias and e20<e50<e200 and last.close<prior.low and last.close<last.open and prior.high>last.high and rsi<50
  if not buy and not sell:return None
  direction='BUY' if buy else 'SELL';swing=min(x.low for x in m5[-5:]) if buy else max(x.high for x in m5[-5:]);atr_stop=price-atr if buy else price+atr;stop=min(swing,atr_stop) if buy else max(swing,atr_stop);risk=abs(price-stop)
  if risk<=0:return None
  target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300 if symbol=='XAUUSDC' else 1500)));confidence=max(Decimal(0),min(Decimal(100),(Decimal(1)+spread_score+Decimal(1)+Decimal(1))*Decimal(25)))
  # Limit-entry: buy the pullback to the mid-point of the last bullish candle, or sell the
  # retrace to the mid-point of the last bearish candle, instead of chasing at market.
  entry_type='limit';limit_price=price-(price-prior.low)*Decimal('0.5') if buy else price+(prior.high-price)*Decimal('0.5')
  # Use market only if there is no pullback (limit would be worse than current price)
  if (buy and limit_price>=price) or (not buy and limit_price<=price):entry_type='market';limit_price=price
  return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'{direction} CHOCH continuation confirmed after opposite structure invalidation.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M5',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'rsi':str(rsi),'spread':str(tick.spread),'ema20':str(e20),'ema50':str(e50),'ema200':str(e200),'choch_direction':direction,'trend':trend,'entry_type':entry_type,'limit_price':str(limit_price)})
