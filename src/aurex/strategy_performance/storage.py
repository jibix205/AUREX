"""Public immutable outcome storage contract and JSON-lines adapter."""
import json
from pathlib import Path
from typing import Protocol

from aurex.strategy_performance.models import TradeOutcome


class StrategyPerformanceStorage(Protocol):
 def load_trade_outcomes(self): ...
 def append_trade_outcome(self,outcome:TradeOutcome): ...
class JsonlStrategyPerformanceStorage:
 def __init__(self,path:Path):self.path=path
 def load_trade_outcomes(self):
  if not self.path.exists():return ()
  return tuple(TradeOutcome.model_validate(json.loads(x)) for x in self.path.read_text(encoding='utf-8').splitlines() if x)
 def append_trade_outcome(self,outcome):
  self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(outcome.model_dump(mode='json'),sort_keys=True)+'\n')
