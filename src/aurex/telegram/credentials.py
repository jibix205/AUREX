"""Secure transient MT5 login wizard; passwords never enter persistent session data."""
from dataclasses import dataclass

from aurex.secrets import SecretProvider


@dataclass
class PendingLogin:
 account: str|None=None; password: str|None=None; server: str|None=None
class MT5LoginWizard:
 def __init__(self,broker,secrets:SecretProvider,key_prefix:str='aurex.mt5'):self.broker,self.secrets,self.key_prefix=broker,secrets,key_prefix;self._pending={}
 def begin(self,user_id):self._pending[user_id]=PendingLogin()
 def account(self,user_id,value):self._pending[user_id].account=value
 def password(self,user_id,value):self._pending[user_id].password=value
 def server(self,user_id,value):self._pending[user_id].server=value
 async def validate_and_store(self,user_id):
  item=self._pending[user_id]
  if not all((item.account,item.password,item.server)):raise ValueError('MT5 login wizard is incomplete.')
  try:
   await self.broker.connect_account(item.account,item.password,item.server)
   report=await self.broker.inspect_capabilities()
   if report.account.account_number != item.account:raise ValueError('Broker account does not match submitted account.')
   self.secrets.store(f'{self.key_prefix}.login',item.account);self.secrets.store(f'{self.key_prefix}.password',item.password);self.secrets.store(f'{self.key_prefix}.server',item.server)
   return report
  finally:
   item.password=None;self._pending.pop(user_id,None)

 def logout(self):
  """Delete persisted MT5 credentials through SecretProvider only."""
  for suffix in ('login','password','server'):self.secrets.delete(f'{self.key_prefix}.{suffix}')
