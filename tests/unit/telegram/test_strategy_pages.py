import asyncio

from aurex.orchestration.catalog import StrategyDescriptor
from aurex.telegram.strategy_pages import StrategyCatalogPageService


class C:
 def __init__(self):self.calls=[]
 def installed(self):return (StrategyDescriptor('p','Plugin','1','desc',2,True,('X',),('M1',)),)
 def enable(self,x):self.calls.append(('enable',x))
 def disable(self,x):self.calls.append(('disable',x))
class L:
 def __init__(self):self.calls=[]
 def reload(self,x):self.calls.append(x)
def test_strategy_catalog_page_and_public_actions():
 async def run():
  c=C();l=L();s=StrategyCatalogPageService(c,l);assert 'Plugin' in await s.render();s.enable('p');s.disable('p');s.reload('p');assert c.calls==[('enable','p'),('disable','p')] and l.calls==['p']
 asyncio.run(run())
