import asyncio
from types import SimpleNamespace
from aurex.telegram.control_center import TelegramControlCenter
from aurex.telegram.navigation import NavigationManager
class Dash:
 async def page(self,name):return type('P',(),{'render':lambda self:f'page:{name}'})()
class Transport:
 def __init__(self):self.messages=[];self.answers=[]
 async def answer_callback(self,c):self.answers.append(c)
 async def send_message(self,chat,text,*args):self.messages.append(text)
class Controls:
 def __init__(self):self.calls=[]
 async def start(self):self.calls.append('start')
 async def pause(self):self.calls.append('pause')
 async def resume(self):self.calls.append('resume')
 async def restart(self):self.calls.append('restart')
 async def stop(self):self.calls.append('stop')
class Strategies:
 def __init__(self):self.calls=[]
 def enable(self,x):self.calls.append(('enable',x))
 def disable(self,x):self.calls.append(('disable',x))
 def reload(self,x):self.calls.append(('reload',x))
class User: user_id='u'
def test_control_center_public_page_control_strategy_and_navigation_flow():
 async def run():
  t=Transport();c=Controls();s=Strategies();center=TelegramControlCenter(t,Dash(),c,s,navigation=NavigationManager())
  await center.handle('chat','1','dashboard',User());await center.handle('chat','2','refresh:health',User());await center.handle('chat','3','start',User());await center.handle('chat','4','strategy:enable:ema',User());await center.handle('chat','5','home',User())
  assert c.calls==['start'] and s.calls==[('enable','ema')] and t.messages[:2]==['page:dashboard','page:health']
 asyncio.run(run())
