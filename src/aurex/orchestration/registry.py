"""Deterministic strategy registry; strategies remain isolated signal producers."""
from aurex.core.contracts.strategy import StrategyPlugin


class StrategyRegistry:
 def __init__(self)->None:self._items:dict[str,StrategyPlugin]={};self._enabled:dict[str,bool]={}
 def register(self,strategy:StrategyPlugin)->None:
  if not isinstance(strategy,StrategyPlugin):raise TypeError('Invalid strategy implementation.')
  if strategy.strategy_id in self._items:raise ValueError(f'Duplicate strategy ID: {strategy.strategy_id}')
  self._items[strategy.strategy_id]=strategy;self._enabled[strategy.strategy_id]=True
 def remove(self,strategy_id:str)->None:self._items.pop(strategy_id);self._enabled.pop(strategy_id)
 def enable(self,strategy_id:str)->None:self._enabled[strategy_id]=True
 def disable(self,strategy_id:str)->None:self._enabled[strategy_id]=False
 def get(self,strategy_id:str)->StrategyPlugin:return self._items[strategy_id]
 def all(self)->tuple[StrategyPlugin,...]:return tuple(self._items.values())
 def enabled(self)->tuple[StrategyPlugin,...]:return tuple(sorted((x for k,x in self._items.items() if self._enabled[k]),key=lambda x:(getattr(x,'priority',100),x.strategy_id)))
