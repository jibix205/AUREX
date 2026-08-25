"""Deterministic volatility expansion breakout continuation strategy."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator, SpreadValidator


@dataclass(frozen=True)
class VolatilityBreakoutConfiguration:
 atr_period:int=14;minimum_atr:Decimal=Decimal('0.01');minimum_expansion:Decimal=Decimal('1.3');reward_risk:Decimal=Decimal(2);range_bars:int=10
class VolatilityBreakoutStrategy:
 strategy_id='volatility_breakout';priority=60;name='Volatility Breakout';version='1.0.0';description='M1 volatility expansion breakout with multi-timeframe trend alignment.'
 manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M1',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
 def __init__(self,market_data,configuration=VolatilityBreakoutConfiguration()):self.market_data,self.configuration=market_data,configuration
 async def initialize(self,configuration):return None
 async def shutdown(self):return None
 async def evaluate(self,context):
  p=context.market_data or self.market_data;return [x for s in context.enabled_symbols if s in self.manifest.supported_symbols for x in [self._proposal(p,s)] if x]
 def _proposal(self,p,symbol):
  tick=p.latest_tick(symbol);caps=p.symbol_capabilities(symbol);status=p.market_status(symbol)
  if not tick or not caps or not status:return None
  try:session=p.session_snapshot(symbol)
  except RuntimeError:return None
  session_ok=session.broker_session_open and (session.continuous_market if symbol=='BTCUSDC' else (session.london_open or session.new_york_open)) and not session.rollover_active
  if not session_ok or not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
  m1=p.candles(symbol,Timeframe.M1,240);m5=p.candles(symbol,Timeframe.M5,205);h1=p.candles(symbol,Timeframe.H1,205);h4=p.candles(symbol,Timeframe.H4,205);d1=p.candles(symbol,Timeframe.D1,205);structure=p.market_structure(symbol,Timeframe.M15)
  if min(len(m1),len(m5),len(h1),len(h4),len(d1))<205 or not structure:return None
  closes=[x.close for x in m1];e20=IndicatorCalculator.ema(closes,20);e50=IndicatorCalculator.ema(closes,50);e200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(m1,self.configuration.atr_period);historical=[IndicatorCalculator.atr(m1[:-i],self.configuration.atr_period) for i in range(1,11)];avg=sum((x for x in historical if x),Decimal(0))/Decimal(len([x for x in historical if x]));rsi=IndicatorCalculator.rsi(closes,14);h1ema=IndicatorCalculator.ema([x.close for x in h1],200);h4ema=IndicatorCalculator.ema([x.close for x in h4],200);d1ema=IndicatorCalculator.ema([x.close for x in d1],200)
  if None in (e20,e50,e200,atr,rsi,h1ema,h4ema,d1ema) or not avg or atr<self.configuration.minimum_atr:return None
  last,prior=m1[-1],m1[-2];range_high=max(x.high for x in m1[-self.configuration.range_bars-1:-1]);range_low=min(x.low for x in m1[-self.configuration.range_bars-1:-1]);price=(tick.bid+tick.ask)/Decimal(2);trend=str(structure.trend);expansion=atr/avg
  buy=expansion>=self.configuration.minimum_expansion and h1[-1].close>h1ema and h4[-1].close>h4ema and d1[-1].close>d1ema and trend=='bullish' and last.close>range_high and last.close>last.open and last.close>prior.high and rsi>60 and e20>e50>e200
  sell=expansion>=self.configuration.minimum_expansion and h1[-1].close<h1ema and h4[-1].close<h4ema and d1[-1].close<d1ema and trend=='bearish' and last.close<range_low and last.close<last.open and last.close<prior.low and rsi<40 and e20<e50<e200
  if not buy and not sell:return None
  direction='BUY' if buy else 'SELL';stop=min(range_low,price-atr) if buy else max(range_high,price+atr);risk=abs(price-stop)
  if risk<=0:return None
  target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300 if symbol=='XAUUSDC' else 1500)));confidence=max(Decimal(0),min(Decimal(100),(min(Decimal(2),expansion)/2+spread_score+Decimal(1)+Decimal(1))*Decimal(25)))
  return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'{direction} ATR expansion breakout confirmed.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M1',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'atr_expansion_ratio':str(expansion),'rsi':str(rsi),'spread':str(tick.spread),'ema20':str(e20),'ema50':str(e50),'ema200':str(e200),'breakout_range':f'{range_low}:{range_high}','trend':trend,'session':'continuous' if session.continuous_market else 'London/New York'})
