"""Additive strategy metadata/catalog layer; no strategy execution behavior."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class StrategyDescriptor:
 strategy_id:str;name:str;version:str;description:str;priority:int;enabled:bool;symbols:tuple[str,...];timeframes:tuple[str,...]
class StrategyMetadataProvider(Protocol):
 def descriptor(self,strategy)->StrategyDescriptor:...
class DefaultStrategyMetadataProvider:
 def descriptor(self,strategy):
  return StrategyDescriptor(strategy.strategy_id,getattr(strategy,'name',strategy.strategy_id),getattr(strategy,'version','unknown'),getattr(strategy,'description',''),getattr(strategy,'priority',100),True,tuple(getattr(strategy,'supported_symbols',())),tuple(getattr(strategy,'supported_timeframes',())))
class StrategyCatalog:
 def __init__(self,registry,metadata=DefaultStrategyMetadataProvider()):self.registry,self.metadata=registry,metadata
 def installed(self):return tuple(self.metadata.descriptor(s) for s in self.registry.all())
 def enable(self,strategy_id):self.registry.enable(strategy_id)
 def disable(self,strategy_id):self.registry.disable(strategy_id)
