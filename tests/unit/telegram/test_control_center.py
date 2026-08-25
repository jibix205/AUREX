import asyncio
from types import SimpleNamespace

from aurex.telegram.control_center import TelegramControlCenter
from aurex.telegram.dashboard_manager import PersistentDashboardManager
from aurex.telegram.state import TelegramStateRepository
from aurex.telegram.transport import TelegramTransportError


class D:
 async def page(self,n):return type('P',(),{'render':lambda self:n})()
class T:
 def __init__(self):self.edits=[]
 async def answer_callback(self,x):pass
 async def send_message(self,*x,**kwargs):self.message=x[1]
 async def edit_message(self,*x,**kwargs):self.edits.append(x);self.message=x[2];self.markup=x[3]
class S:
 def __init__(self):self.v=[]
 def enable(self,x):self.v.append(('enable',x))
 def disable(self,x):self.v.append(('disable',x))
def test_control_center_routes_strategy_callbacks():
 async def run():
  t=T();s=S();c=TelegramControlCenter(t,D(),None,s);await c.handle('c','id','strategy:enable:ema');assert s.v==[('enable','ema')]
 asyncio.run(run())

def test_control_center_routes_mode_warning_and_acceptance():
 async def run():
  class M:
   def __init__(self):self.accepted=False
   def warning(self,u,m):return f'warning {m}'
   async def accept(self,u):self.accepted=True;return SimpleNamespace(runtime_mode='demo')
  t=T();m=M();c=TelegramControlCenter(t,D(),None,account_modes=m);await c.handle('c','id','mode:demo',SimpleNamespace(user_id='u'),'42');assert t.message=='warning demo'
  buttons=[button for row in t.markup['inline_keyboard'] for button in row]
  assert any(button['callback_data']=='aurex:mode:accept' for button in buttons)
  assert any(button['callback_data']=='aurex:mode:cancel' for button in buttons)
  await c.handle('c','id','mode:accept',SimpleNamespace(user_id='u'),'42');assert t.message=='Runtime mode set to demo.' and m.accepted
  assert t.edits[-1][1]=='42'
 asyncio.run(run())

def test_control_center_ignores_telegram_noop_edit_errors():
 async def run():
  class NoopTransport(T):
   async def answer_callback(self,x):raise TelegramTransportError('Bad Request: query is too old and response timeout expired or query ID is invalid')
   async def edit_message(self,*x):raise TelegramTransportError('Bad Request: message is not modified: specified new message content and reply markup are exactly the same')
  t=NoopTransport();c=TelegramControlCenter(t,D(),None)
  await c.handle('c','old','dashboard',SimpleNamespace(user_id='u'),'42')
 asyncio.run(run())

def test_control_center_updates_the_message_that_was_tapped(tmp_path):
 async def run():
  t=T();states=TelegramStateRepository(tmp_path/'states.json')
  state=states.get('c');state.dashboard_message_id=126;states.save(state)
  dashboard=PersistentDashboardManager(t,states)
  c=TelegramControlCenter(t,D(),None,dashboard=dashboard,states=states)
  await c.handle('c','callback','dashboard',SimpleNamespace(user_id='u'),'154')
  assert states.get('c').dashboard_message_id==154
  assert t.edits[-1][1]==154
 asyncio.run(run())
