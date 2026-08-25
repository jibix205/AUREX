import asyncio

from aurex.telegram.credentials import MT5LoginWizard


class Secrets:
 def __init__(self):self.data={}
 def store(self,k,v):self.data[k]=v
class Broker:
 async def connect_account(self,*a):pass
 async def inspect_capabilities(self):
  class A: account_number='1'
  class R: account=A()
  return R()
def test_wizard_stores_only_after_validation_and_clears_transient_password():
 async def run():
  s=Secrets();w=MT5LoginWizard(Broker(),s);w.begin('u');w.account('u','1');w.password('u','secret');w.server('u','demo');await w.validate_and_store('u');assert s.data['aurex.mt5.login']=='1' and 'u' not in w._pending
 asyncio.run(run())
