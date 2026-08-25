import asyncio

from aurex.telegram.control_center import TelegramControlCenter


class D:
 async def page(self,n):return type('P',(),{'render':lambda self:f'refreshed:{n}'})()
class T:
 def __init__(self):self.messages=[]
 async def answer_callback(self,x):pass
 async def send_message(self,*x):self.messages.append(x[1])
def test_refresh_callback_renders_authoritative_page():
 async def run():
  t=T();await TelegramControlCenter(t,D(),None).handle('c','id','refresh:health');assert t.messages[0]=='refreshed:health'
 asyncio.run(run())
