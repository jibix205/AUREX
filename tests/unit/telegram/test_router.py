import asyncio

from aurex.telegram.router import TelegramCallbackRouter


class D:
 async def page(self,n):return type('P',(),{'render':lambda self:'Dashboard'})()
class C:
 def __init__(self):self.calls=[]
 async def start(self):self.calls.append('start')
class T:
 def __init__(self):self.calls=[]
 async def answer_callback(self,x):self.calls.append(('answer',x))
 async def send_message(self,*x):self.calls.append(('message',x[1]))
def test_router_dashboard_and_runtime_control():
 async def run():
  t=T();c=C();r=TelegramCallbackRouter(D(),c,t);await r.route('chat','cb','dashboard');await r.route('chat','cb','start');assert c.calls==['start'] and len(t.calls)==4
 asyncio.run(run())
