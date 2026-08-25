"""Deterministic M1 EMA pullback continuation strategy."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator, SessionValidator, SpreadValidator


@dataclass(frozen=True)
class EMAPullbackScalperConfiguration:
    atr_period:int=14
    minimum_atr:Decimal=Decimal('0.01')
    stop_atr_multiplier:Decimal=Decimal(1)
    reward_risk:Decimal=Decimal(2)
    pullback_atr_multiple:Decimal=Decimal('0.5')

class EMAPullbackScalper:
    strategy_id='ema_pullback_scalper';priority=15;name='EMA Pullback Scalper';version='1.0.0';description='M1 continuation entries aligned with M5 structure and M15 bias.'
    manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M1',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
    def __init__(self,market_data,configuration=EMAPullbackScalperConfiguration()):self.market_data,self.configuration=market_data,configuration
    async def initialize(self,configuration):return None
    async def shutdown(self):return None
    async def evaluate(self,context):
        provider=context.market_data or self.market_data
        return [proposal for symbol in context.enabled_symbols if symbol in self.manifest.supported_symbols for proposal in [self._proposal(provider,symbol)] if proposal]
    def _proposal(self,p,symbol):
        tick=p.latest_tick(symbol);caps=p.symbol_capabilities(symbol);status=p.market_status(symbol)
        if not tick or not caps or not status or not SessionValidator().allowed(symbol,status):return None
        if not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
        m1=p.candles(symbol,Timeframe.M1,220);m15=p.candles(symbol,Timeframe.M15,205);m5_structure=p.market_structure(symbol,Timeframe.M5)
        if len(m1)<205 or len(m15)<200 or not m5_structure:return None
        closes=[c.close for c in m1];ema20=IndicatorCalculator.ema(closes,20);ema50=IndicatorCalculator.ema(closes,50);ema200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(m1,self.configuration.atr_period);rsi=IndicatorCalculator.rsi(closes,14);bias=IndicatorCalculator.ema([c.close for c in m15],200)
        if None in (ema20,ema50,ema200,atr,rsi,bias) or atr<self.configuration.minimum_atr:return None
        last,prior=m1[-1],m1[-2];price=(tick.bid+tick.ask)/Decimal(2);structure=str(m5_structure.trend)
        buy=ema20>ema50>ema200 and m15[-1].close>bias and structure=='bullish' and abs(prior.close-ema20)<=atr*self.configuration.pullback_atr_multiple and last.close>last.open and rsi>50
        sell=ema20<ema50<ema200 and m15[-1].close<bias and structure=='bearish' and abs(prior.close-ema20)<=atr*self.configuration.pullback_atr_multiple and last.close<last.open and rsi<50
        if not buy and not sell:return None
        direction='BUY' if buy else 'SELL';swing=min(c.low for c in m1[-5:]) if buy else max(c.high for c in m1[-5:]);atr_stop=price-atr*self.configuration.stop_atr_multiplier if buy else price+atr*self.configuration.stop_atr_multiplier;stop=min(swing,atr_stop) if buy else max(swing,atr_stop);risk=abs(price-stop)
        if risk<=0:return None
        target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk
        alignment=Decimal(1);trend_strength=min(Decimal(1),abs(ema20-ema50)/atr);rsi_score=(rsi-50)/50 if buy else (50-rsi)/50;spread_score=max(Decimal(0),Decimal(1)-tick.spread/(caps.point*Decimal(300 if symbol=='XAUUSDC' else 1500)));confidence=max(Decimal(0),min(Decimal(100),(alignment+trend_strength+rsi_score+spread_score)*Decimal(25)))
        return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'M1 EMA pullback {direction}; M15 bias and M5 structure confirmed.',confidence_hint=float(confidence/100),timestamp=datetime.now(UTC),timeframe='M1',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'spread':str(tick.spread),'atr':str(atr),'rsi':str(rsi),'ema20':str(ema20),'ema50':str(ema50),'ema200':str(ema200),'trend':structure})
