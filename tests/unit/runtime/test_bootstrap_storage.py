from pathlib import Path

from aurex.runtime.bootstrap import RuntimeBootstrap, RuntimeDependencies
from aurex.strategy_performance.storage import JsonlStrategyPerformanceStorage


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
def test_bootstrap_accepts_optional_strategy_performance_storage(tmp_path):
 root=Path('/home/user/AUREX');b=RuntimeBootstrap(root,RuntimeDependencies(gateway_factory=Gateway,strategy_performance_storage=JsonlStrategyPerformanceStorage(tmp_path/'out.jsonl')));assert b.build().knowledge
