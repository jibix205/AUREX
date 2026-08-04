from dataclasses import dataclass
from typing import Mapping
from pydantic import BaseModel,ConfigDict,Field
class PluginManifest(BaseModel):
 model_config=ConfigDict(frozen=True)
 plugin_id:str=Field(min_length=1);name:str;version:str;author:str='';description:str='';compatible_runtime_versions:tuple[str,...]=();compatible_api_version:str='1';dependencies:tuple[str,...]=();supported_symbols:tuple[str,...]=();supported_timeframes:tuple[str,...]=();supported_execution_modes:tuple[str,...]=();required_permissions:tuple[str,...]=();configuration_schema:dict[str,object]=Field(default_factory=dict);enabled_by_default:bool=False;checksum:str|None=None
class CompatibilityReport(BaseModel):
 model_config=ConfigDict(frozen=True)
 compatible:bool;plugin_id:str;reasons:tuple[str,...]=()
@dataclass(frozen=True)
class PluginRecord:
 manifest:PluginManifest;plugin:object;enabled:bool
