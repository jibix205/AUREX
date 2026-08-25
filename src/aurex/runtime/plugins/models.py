from pydantic import BaseModel, ConfigDict, Field


class RuntimeStrategyConfiguration(BaseModel): model_config=ConfigDict(frozen=True);enabled_strategies:tuple[str,...]=();disabled_strategies:tuple[str,...]=();symbol_filters:dict[str,tuple[str,...]]=Field(default_factory=dict);execution_modes:tuple[str,...]=();priority_overrides:dict[str,int]=Field(default_factory=dict);maximum_enabled_strategies:int=0;default_strategy_state:bool=False
class RuntimePluginReport(BaseModel): model_config=ConfigDict(frozen=True);discovered:tuple[str,...];enabled:tuple[str,...];disabled:tuple[str,...];rejected:dict[str,str]
