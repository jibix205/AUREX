"""Validated symbol configuration through broker capability reports and profile editor."""
from dataclasses import dataclass
from decimal import Decimal
@dataclass(frozen=True)
class SymbolView:
 canonical_symbol:str;broker_symbol:str;asset_class:str;tradable:bool;timeframes:tuple[str,...];spread_limit_points:int|None;session_source:str
class SymbolConfigurationService:
 def __init__(self,profile_editor,capabilities):self.profile_editor,self.capabilities=profile_editor,capabilities
 def available(self):
  profile=self.profile_editor.current_profile;settings=getattr(profile,'symbol_configuration',{})
  return tuple(SymbolView(x.canonical_symbol,x.broker_symbol,str(x.asset_class),x.trading_allowed,tuple(settings.get(x.canonical_symbol,{}).get('timeframes',[])),settings.get(x.canonical_symbol,{}).get('spread_limit_points'),x.trading_hours_source) for x in self.capabilities.symbols)
 def enable(self,symbol):
  found=next((x for x in self.capabilities.symbols if x.canonical_symbol==symbol and x.trading_allowed),None)
  if not found:raise ValueError('Symbol is unavailable or not tradable.')
  profile=self.profile_editor.current_profile;symbols=tuple(sorted(set(profile.enabled_symbols)|{symbol}));return self.profile_editor.update({'enabled_symbols':symbols})
 def disable(self,symbol):
  profile=self.profile_editor.current_profile;return self.profile_editor.update({'enabled_symbols':tuple(x for x in profile.enabled_symbols if x!=symbol)})
 def configure(self,symbol,timeframes,spread_limit_points,session):
  profile=self.profile_editor.current_profile;settings=dict(getattr(profile,'symbol_configuration',{}));settings[symbol]={'timeframes':list(timeframes),'spread_limit_points':spread_limit_points,'session':session};return self.profile_editor.update({'symbol_configuration':settings})
