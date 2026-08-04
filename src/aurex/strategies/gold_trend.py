"""Deterministic multi-timeframe XAUUSDC trend continuation strategy."""
from dataclasses import dataclass
from datetime import UTC,datetime
from decimal import Decimal
from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator,SessionValidator,SpreadValidator
@dataclass(frozen=True)
class GoldTrendConfiguration:
 atr_period:int=14;minimum_atr:Decimal=Decimal('0.01');reward_risk:Decimal=Decimal('2');pullback_atr_multiple:Decimal=Decimal('0.5')
class GoldTrendStrategy:
 strategy_id='gold_trend';priority=18;name='Gold Trend Strategy';version='1.0.0';description='Multi-timeframe XAUUSDC trend continuation during London/New York sessions.'
 manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC',),supported_timeframes=('M1',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
 def __init__(self,market_data,configuration=GoldTrendConfiguration()):self.market_data,self.configuration=market_data,configuration
 async def initialize(self,configuration):return None
 async def shutdown(self):return None
 async def evaluate(self,context):
  p=context.market_data or self.market_data
  return [x for s in context.enabled_symbols if s=='XAUUSDC' for x in [self._proposal(p,s)] if x]
 def _proposal(self,p,symbol):
  tick=p.latest_tick(symbol);caps=p.symbol_capabilities(symbol);status=p.market_status(symbol)
  if not tick or not caps or not status:return None
  try:session=p.session_snapshot(symbol)
  except RuntimeError:return None
  if not session.broker_session_open or not (session.london_open or session.new_york_open) or session.rollover_active or not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
  m1=p.candles(symbol,Timeframe.M1,220);h1=p.candles(symbol,Timeframe.H1,205);h4=p.candles(symbol,Timeframe.H4,205);d1=p.candles(symbol,Timeframe.D1,205);m15=p.market_structure(symbol,Timeframe.M15);m5=p.market_structure(symbol,Timeframe.M5)
  if len(m1)<205 or len(h1)<200 or len(h4)<200 or len(d1)<200 or not m15 or not m5:return None
  closes=[x.close for x in m1];e20=IndicatorCalculator.ema(closes,20);e50=IndicatorCalculator.ema(closes,50);e200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(m1,self.configuration.atr_period);rsi=IndicatorCalculator.rsi(closes,14);h1ema=IndicatorCalculator.ema([x.close for x in h1],200);h4ema=IndicatorCalculator.ema([x.close for x in h4],200);d1ema=IndicatorCalculator.ema([x.close for x in d1],200)
  if None in (e20,e50,e200,atr,rsi,h1ema,h4ema,d1ema) or atr<self.configuration.minimum_atr:return None
  last,prior=m1[-1],m1[-2];price=(tick.bid+tick.ask)/Decimal(2);m15trend,m5trend=str(m15.trend),str(m5.trend)
  buy=h4[-1].close>h4ema and h1[-1].close>h1ema and d1[-1].close>d1ema and m15trend=='bullish' and m5trend=='bullish' and e20>e50>e200 and abs(prior.close-e20)<=atr*self.configuration.pullback_atr_multiple and last.close>last.open and rsi>55
  sell=h4[-1].close<h4ema and h1[-1].close<h1ema and d1[-1].close<d1ema and m15trend=='bearish' and m5trend=='bearish' and e20<e50<e200 and abs(prior.close-e20)<=atr*self.configuration.pullback_atr_multiple and last.close<last.open and rsi<45
  if not buy and not sell:return None
  direction='BUY' if buy else 'SELL';swing=min(x.low for x in m1[-5:]) if buy else max(x.high for x in m1[-5:]);atr_stop=price-atr if buy else price+atr;stop=min(swing,atr_stop) if buy else max(swing,atr_stop);risk=abs(price-stop)
  if risk<=0:return None
  target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300)));confidence=max(Decimal(0),min(Decimal(100),(Decimal(1)+spread_score+Decimal(1)+Decimal(1))*Decimal(25)))
  return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'{direction} multi-timeframe gold trend continuation.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M1',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'rsi':str(rsi),'spread':str(tick.spread),'ema20':str(e20),'ema50':str(e50),'ema200':str(e200),'trend':m15trend,'session':'London/New York','structure':f'M15={m15trend},M5={m5trend}'})
