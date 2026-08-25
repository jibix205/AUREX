"""Deterministic EMA trend continuation strategy plugin."""
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe
from aurex.plugins import PluginManifest
from aurex.strategy_data import IndicatorCalculator, SessionValidator, SpreadValidator


@dataclass(frozen=True)
class EMATrendConfiguration:
    execution_timeframe: Timeframe = Timeframe.M5
    atr_period: int = 14
    pullback_atr_multiple: Decimal = Decimal("0.35")
    reward_risk: Decimal = Decimal(2)

class EMATrendContinuation:
    strategy_id='ema_trend_continuation';priority=20;name='EMA Trend Continuation';version='1.0.0';description='Trend continuation after EMA20 pullback confirmation.'
    manifest=PluginManifest(plugin_id=strategy_id,name=name,version=version,author='AUREX',description=description,compatible_runtime_versions=('1.0.0',),supported_symbols=('XAUUSDC','BTCUSDC'),supported_timeframes=('M5',),supported_execution_modes=('paper','demo','live'),enabled_by_default=False)
    def __init__(self,market_data,configuration=EMATrendConfiguration()):self.market_data,self.configuration=market_data,configuration
    async def initialize(self,configuration):return None
    async def shutdown(self):return None
    async def evaluate(self,context):
        provider=context.market_data or self.market_data
        proposals=[]
        for symbol in context.enabled_symbols:
            if symbol not in self.manifest.supported_symbols:continue
            proposal=self._proposal(provider,symbol,context)
            if proposal:proposals.append(proposal)
        return proposals
    def _proposal(self,p,symbol,context):
        status=p.market_status(symbol);caps=p.symbol_capabilities(symbol);tick=p.latest_tick(symbol)
        if not status or not caps or not tick or not SessionValidator().allowed(symbol,status):return None
        if not SpreadValidator().allowed(symbol,tick.spread,caps.point):return None
        execution=p.candles(symbol,self.configuration.execution_timeframe,220)
        if len(execution)<205:return None
        closes=[c.close for c in execution];ema20=IndicatorCalculator.ema(closes,20);ema50=IndicatorCalculator.ema(closes,50);ema200=IndicatorCalculator.ema(closes,200);atr=IndicatorCalculator.atr(execution,self.configuration.atr_period)
        if None in (ema20,ema50,ema200,atr) or atr<=0:return None
        # Higher-timeframe bias must agree; unavailable history prevents a proposal.
        biases=[]
        for timeframe in (Timeframe.D1,Timeframe.H4,Timeframe.H1):
            values=[c.close for c in p.candles(symbol,timeframe,205)]
            if len(values)<200:return None
            bias=IndicatorCalculator.ema(values,200)
            biases.append(values[-1]>bias)
        last,previous=execution[-1],execution[-2];price=(tick.bid+tick.ask)/Decimal(2)
        buy=ema20>ema50>ema200 and all(biases) and last.close>last.open and abs(previous.close-ema20)<=atr*self.configuration.pullback_atr_multiple
        sell=ema20<ema50<ema200 and not any(biases) and last.close<last.open and abs(previous.close-ema20)<=atr*self.configuration.pullback_atr_multiple
        if not buy and not sell:return None
        direction='BUY' if buy else 'SELL';stop=min(c.low for c in execution[-5:]) if buy else max(c.high for c in execution[-5:]);risk=abs(price-stop)
        if risk<=0:return None
        target=price+risk*self.configuration.reward_risk if buy else price-risk*self.configuration.reward_risk
        return TradeProposal(strategy_id=self.strategy_id,symbol=symbol,direction=direction,rationale=f'EMA20/50/200 {direction} continuation; ATR={atr}',confidence_hint=.72,timestamp=datetime.now(UTC),timeframe=self.configuration.execution_timeframe.value,entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'spread':str(tick.spread),'atr':str(atr),'ema20':str(ema20),'ema50':str(ema50),'ema200':str(ema200),'trend':direction})
