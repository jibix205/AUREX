import asyncio
import pytest
from aurex.core.contracts.strategy import StrategyContext,TradeProposal
from aurex.orchestration import StrategyRegistry
class FakeStrategy:
 def __init__(self,i,priority=1):self._id=i;self.priority=priority
 @property
 def strategy_id(self):return self._id
 async def initialize(self,c):pass
 async def shutdown(self):pass
 async def evaluate(self,c):return []
def test_registry_order_and_duplicate_enable_disable():
 r=StrategyRegistry();r.register(FakeStrategy('b',2));r.register(FakeStrategy('a',1));assert [x.strategy_id for x in r.enabled()]==['a','b']
 r.disable('a');assert [x.strategy_id for x in r.enabled()]==['b']
 with pytest.raises(ValueError):r.register(FakeStrategy('b'))
