import asyncio
from decimal import Decimal
from types import SimpleNamespace
from aurex.core.contracts.strategy import TradeProposal
from aurex.risk.models import RiskPolicy, SizingMode
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
class E:
 async def publish(self,e):pass
class Plugin:
 async def evaluate(self,c):return [TradeProposal(strategy_id='p',symbol='X',direction='BUY',rationale='x',confidence_hint=.8)]
class Plugins:
 def enabled(self):return (SimpleNamespace(plugin=Plugin()),)
class C:
 def coordinate(self,p):return SimpleNamespace(accepted_proposals=p)
class N:
 def evaluate(self,p):return SimpleNamespace(accepted_proposals=p)
class A:
 def evaluate(self,p):return SimpleNamespace(accepted_proposals=p)
class AI:
 async def evaluate(self,p,c):return SimpleNamespace(accepted=True)
class R:
 async def evaluate(self,*x):return SimpleNamespace(approved=True)
class X:
 async def execute(self,x):return SimpleNamespace(status='open')
def test_pipeline_composes_all_public_stages():
 async def run():
  pipe=RuntimeTradingPipeline(Plugins(),C(),N(),A(),AI(),R(),X(),lambda *x: asyncio.sleep(0,result={'correlation_id':'c'}),lambda *x:('r','a','p'),lambda *x:'e',E());result=await pipe.run();assert len(result.executions)==1
 asyncio.run(run())

def test_confirmed_manual_proposal_uses_ai_risk_and_execution_stages():
 async def run():
  decision=SimpleNamespace(accepted=True,explanation='ok',trade_confidence=.8)
  risk=SimpleNamespace(approved=True,rejection_reasons=(),explanation='ok',approved_lot_size=.02,validated_stop_loss=1.1,validated_take_profit=1.4)
  execution=SimpleNamespace(status='open',explanation='accepted',order_id='o1',position_id='p1',fill=SimpleNamespace(volume=.02,price=1.2))
  ai=SimpleNamespace(evaluate=lambda *args: asyncio.sleep(0,result=decision))
  risk_engine=SimpleNamespace(evaluate=lambda *args: asyncio.sleep(0,result=risk))
  execution_engine=SimpleNamespace(execute=lambda *args: asyncio.sleep(0,result=execution))
  pipe=RuntimeTradingPipeline(Plugins(),C(),N(),A(),ai,risk_engine,execution_engine,lambda *x: asyncio.sleep(0,result={'correlation_id':'c'}),lambda *x:('r','a','p'),lambda *x:'e',E())
  proposal=TradeProposal(strategy_id='manual',symbol='BTCUSDC',direction='BUY',rationale='operator',confidence_hint=.5,entry_price=1.2,stop_loss=1.1,take_profit=1.4)
  result=await pipe.execute_manual(proposal)
  assert result['status']=='open' and result['position_id']=='p1' and result['stage']=='execution'
 asyncio.run(run())

def test_manual_risk_rejection_reports_safe_lot():
 async def run():
  decision=SimpleNamespace(accepted=True,explanation='ok',trade_confidence=.8)
  rejected=SimpleNamespace(approved=False,rejection_reasons=('max_risk_per_trade',),explanation='risk rejected')
  ai=SimpleNamespace(evaluate=lambda *args: asyncio.sleep(0,result=decision))
  risk_engine=SimpleNamespace(evaluate=lambda *args: asyncio.sleep(0,result=rejected))
  symbol=SimpleNamespace(tick_size=Decimal('1'),tick_value=Decimal('10'),volume_step=Decimal('0.01'),min_volume=Decimal('0.01'),max_volume=Decimal('200'))
  request=SimpleNamespace(symbol=symbol,entry_price=Decimal('100'),stop_loss=Decimal('90'))
  account=SimpleNamespace(balance=Decimal('1000'),daily_risk_used_percent=Decimal('0'))
  policy=RiskPolicy(sizing_mode=SizingMode.FIXED_LOT,fixed_lot=Decimal('0.02'),risk_per_trade_percent=Decimal('2'))
  pipe=RuntimeTradingPipeline(Plugins(),C(),N(),A(),ai,risk_engine,None,lambda *x: asyncio.sleep(0,result={'correlation_id':'c'}),lambda *x:(request,account,policy),lambda *x:'e',E())
  proposal=TradeProposal(strategy_id='manual',symbol='BTCUSDC',direction='SELL',rationale='operator',confidence_hint=.5,entry_price=100,stop_loss=90,take_profit=80,metadata={'lot_multiplier':'25'})
  result=await pipe.execute_manual(proposal)
  assert result['status']=='rejected'
  assert result['requested_lot']=='0.50' and result['requested_risk_percent']=='5.00'
  assert Decimal(result['safe_lot'])==Decimal('0.20') and result['max_risk_money']=='20.00'
 asyncio.run(run())
