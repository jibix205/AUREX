"""Deterministic range-boundary rejection reversal strategy."""
from dataclasses import dataclass
from datetime import UTC,datetime
from decimal import Decimal
from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator,SessionValidator,SpreadValidator
@dataclass(frozen=True)
class RangeReversalConfiguration:
 atr_period:int=14;minimum_atr:Decimal=Decimal('0.01');reward_risk:Decimal=Decimal('2');range_bars:int=20
class RangeReversalStrategy:
 strategy_id='range_reversal';priority=65;name='Range Reversal';version='1.0.0';description='Range boundary sweep and rejection reversal with structure confirmation.'
 manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M1',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
 def __init__(self,market_data,configuration=RangeReversalConfiguration()):self.market_data,self.configuration=market_data,configuration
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
  m1=p.candles(symbol,Timeframe.M1,220);h1=p.candles(symbol,Timeframe.H1,205);h4=p.candles(symbol,Timeframe.H4,205);d1=p.candles(symbol,Timeframe.D1,205);m5=p.market_structure(symbol,Timeframe.M5);m15=p.market_structure(symbol,Timeframe.M15)
  if min(len(m1),len(h1),len(h4),len(d1))<205 or not m5 or not m15:return None
  closes=[x.close for x in m1];atr=IndicatorCalculator.atr(m1,self.configuration.atr_period);rsi=IndicatorCalculator.rsi(closes,14);h1ema=IndicatorCalculator.ema([x.close for x in h1],200);h4ema=IndicatorCalculator.ema([x.close for x in h4],200);d1ema=IndicatorCalculator.ema([x.close for x in d1],200)
  if None in (atr,rsi,h1ema,h4ema,d1ema) or atr<self.configuration.minimum_atr:return None
  last,prior=m1[-1],m1[-2];window=m1[-self.configuration.range_bars-1:-1];high=max(x.high for x in window);low=min(x.low for x in window);price=(tick.bid+tick.ask)/Decimal(2);m5trend,m15trend=str(m5.trend),str(m15.trend)
  # Higher timeframe cannot strongly oppose the reversal.
  buy=last.low<=low and last.close>last.open and last.close>prior.high and rsi<35 and m5trend=='bullish' and m15trend=='bullish' and not (h1[-1].close<h1ema and h4[-1].close<h4ema and d1[-1].close<d1ema)
  sell=last.high>=high and last.close<last.open and last.close<prior.low and rsi>65 and m5trend=='bearish' and m15trend=='bearish' and not (h1[-1].close>h1ema and h4[-1].close>h4ema and d1[-1].close>d1ema)
  if not buy and not sell:return None
  direction='BUY' if buy else 'SELL';stop=min(last.low,price-atr) if buy else max(last.high,price+atr);risk=abs(price-stop)
  if risk<=0:return None
  target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300 if symbol=='XAUUSDC' else 1500)));strength=abs(last.close-last.open)/atr;confidence=max(Decimal(0),min(Decimal(100),(min(Decimal(1),strength)+spread_score+Decimal(1)+Decimal(1))*Decimal(25)))
  return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'{direction} range boundary sweep and rejection confirmed.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M1',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'rsi':str(rsi),'spread':str(tick.spread),'range_high':str(high),'range_low':str(low),'rejection_strength':str(strength),'session':'continuous' if session.continuous_market else 'London/New York','trend':f'M5={m5trend},M15={m15trend}'})
