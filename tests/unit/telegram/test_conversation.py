import asyncio

from aurex.telegram.conversation import ConversationController
from aurex.telegram.session import SessionManager


class W:
 def __init__(self):self._pending={}
 def begin(self,u):self._pending[u]=type('P',(),{})()
 def account(self,u,x):self._pending[u].account=x
 def password(self,u,x):self._pending[u].password=x
 def server(self,u,x):self._pending[u].server=x
 async def validate_and_store(self,u):
  class A: account_number='1'
  class R: account=A()
  return R()
class T:
 def __init__(self):self.deleted=[]
 async def delete_message(self,c,m):self.deleted.append((c,m))
def test_password_message_is_deleted_immediately():
 async def run():
  t=T();c=ConversationController(SessionManager(),W(),t);c.begin_login('u');await c.text('u','c','1','1');await c.text('u','c','2','secret');assert t.deleted==[('c','2')]
 asyncio.run(run())
