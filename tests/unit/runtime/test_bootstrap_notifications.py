from pathlib import Path

from aurex.runtime.bootstrap import RuntimeBootstrap, RuntimeDependencies


class Gateway:
 def initialize(self):return True
 def shutdown(self):pass
 def terminal_info(self):return None
 def account_info(self):return None
 def symbols(self):return []
 def symbol_sessions(self,s):return []
 def market_tick(self,s):return None
 def market_rates(self,s,t,c):return []
 def last_error(self):return ''
class N:
 enabled=False
 async def handle(self,e):pass
def test_bootstrap_accepts_disabled_notification_subscriber():
 assert RuntimeBootstrap(Path('/home/user/AUREX'),RuntimeDependencies(gateway_factory=Gateway,notification_subscriber=N())).build()
