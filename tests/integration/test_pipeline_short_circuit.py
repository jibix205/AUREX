import asyncio
from types import SimpleNamespace
from aurex.core.contracts.strategy import TradeProposal
from aurex.intelligence import EventBus
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
class P:
 strategy_id='p'
 async def evaluate(self,c):return [TradeProposal(strategy_id='p',symbol='X',direction='BUY',rationale='x',confidence_hint=.8)]
class Plugins:
 def enabled(self):return (SimpleNamespace(plugin=P()),)
class Stage:
 def __init__(self,accepted):self.accepted=accepted;self.calls=0
 def coordinate(self,p):self.calls+=1;return SimpleNamespace(accepted_proposals=p if self.accepted else ())
 def evaluate(self,p):self.calls+=1;return SimpleNamespace(accepted_proposals=p if self.accepted else ())
class E:
 async def publish(self,e):pass
class AI:
 def __init__(self,ok):self.ok=ok;self.calls=0
 async def evaluate(self,p,c):self.calls+=1;return SimpleNamespace(accepted=self.ok)
class R:
 def __init__(self,ok):self.ok=ok;self.calls=0
 async def evaluate(self,*x):self.calls+=1;return SimpleNamespace(approved=self.ok)
class X:
 def __init__(self):self.calls=0
 async def execute(self,x):self.calls+=1;return SimpleNamespace(status='open')
def test_coordinator_news_adaptive_and_ai_risk_short_circuits():
 async def run():
  for stage,expected in [('coordinator',0),('news',0),('adaptive',0),('ai',0),('risk',0)]:
   c=Stage(stage!='coordinator');n=Stage(stage!='news');a=Stage(stage!='adaptive');ai=AI(stage!='ai');r=R(stage!='risk');x=X();pipe=RuntimeTradingPipeline(Plugins(),c,n,a,ai,r,x,lambda *x:asyncio.sleep(0,result={'correlation_id':'c'}),lambda *x:('r','a','p'),lambda *x:'e',E());await pipe.run();assert x.calls==expected
 asyncio.run(run())
