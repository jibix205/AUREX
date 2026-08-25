"""Legacy compatibility router; production uses TelegramControlCenter."""
from aurex.telegram.ui import main_menu


class TelegramCallbackRouter:
 def __init__(self,dashboards,controls,transport):self.dashboards,self.controls,self.transport=dashboards,controls,transport
 async def route(self,chat_id,callback_id,action):
  if action in {'dashboard','runtime','strategies','symbols','risk','health','recovery','notifications','reports','news','trades'}:
   page=await self.dashboards.page(action);message=page.render()
  elif action in {'start','pause','resume','restart','stop'}:
   await getattr(self.controls,action)();message=f'Runtime {action} requested.'
  elif action in {'home','back'}:message='AUREX Operator Control Center'
  else:message='Unavailable action.'
  await self.transport.answer_callback(callback_id);await self.transport.send_message(chat_id,message,main_menu())
