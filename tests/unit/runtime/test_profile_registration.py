import asyncio
from types import SimpleNamespace

from aurex.runtime.profile_registration import ProfileAwareRuntimeRegistrar


class A:
 async def readiness(self,x):return SimpleNamespace(ready=False,missing_fields=('risk_history',))
class Ready:
 async def readiness(self,x):return SimpleNamespace(ready=True,missing_fields=())
class Registry:
 def __init__(self):self.handlers=None
 def register(self,handlers):self.handlers=handlers
class Composer:
 def __init__(self):self.called=False
 async def compose(self,profile,services):self.called=True
class Plugins:
 def __init__(self,enabled):self.enabled=enabled
 async def load(self,configuration):return SimpleNamespace(enabled=self.enabled,rejected={})
class Symbols:
 def __init__(self,available):self.available=available
 def available_symbols(self):return self.available
def profile(**overrides):
 values=dict(runtime_mode='paper',account_id='a',enabled_symbols=('XAUUSDC',),enabled_timeframes=('M5',),enabled_strategy_plugins=('s1',),disabled_strategies=(),strategy_priority_overrides={},maximum_enabled_strategies=0,default_strategy_state=False)
 values.update(overrides);return SimpleNamespace(**values)
def test_unready_account_blocks_pipeline_registration():
 async def run():
  r=await ProfileAwareRuntimeRegistrar(A(),None,None).register(SimpleNamespace(account_id='a'),None,None);assert not r.pipeline_registered and r.reasons==('risk_history',)
 asyncio.run(run())

def test_invalid_profile_registers_monitoring_handlers_only():
 async def run():
  registry=Registry();composer=Composer();handlers={'market_poll':object(),'strategy_cycle':object()}
  result=await ProfileAwareRuntimeRegistrar(Ready(),composer,registry).register(profile(runtime_mode='observe'),SimpleNamespace(plugin_service=Plugins(('s1',))),handlers)
  assert not result.pipeline_registered and result.monitoring_mode
  assert registry.handlers=={'market_poll':handlers['market_poll']}
  assert not composer.called
 asyncio.run(run())

def test_symbol_unavailable_registers_monitoring_mode_without_pipeline():
 async def run():
  registry=Registry();composer=Composer();handlers={'market_structure':object(),'trading_pipeline':object()}
  services=SimpleNamespace(plugin_service=Plugins(('s1',)),symbol_provider=Symbols(('BTCUSDC',)))
  result=await ProfileAwareRuntimeRegistrar(Ready(),composer,registry).register(profile(),services,handlers)
  assert not result.pipeline_registered
  assert result.reasons==('symbol_unavailable:XAUUSDC',)
  assert registry.handlers=={'market_structure':handlers['market_structure']}
  assert not composer.called
 asyncio.run(run())

def test_no_enabled_plugins_keeps_runtime_in_monitoring_mode():
 async def run():
  registry=Registry();composer=Composer();handlers={'market_poll':object(),'strategy_pipeline':object()}
  services=SimpleNamespace(plugin_service=Plugins(()),symbol_provider=Symbols(('XAUUSDC',)))
  result=await ProfileAwareRuntimeRegistrar(Ready(),composer,registry).register(profile(enabled_strategy_plugins=()),services,handlers)
  assert not result.pipeline_registered
  assert result.reasons==('no_enabled_strategy_plugins',)
  assert registry.handlers=={'market_poll':handlers['market_poll']}
  assert not composer.called
 asyncio.run(run())

def test_ready_profile_registers_full_pipeline():
 async def run():
  registry=Registry();composer=Composer();handlers={'market_poll':object(),'strategy_cycle':object()}
  services=SimpleNamespace(plugin_service=Plugins(('s1',)),symbol_provider=Symbols(('XAUUSDC',)))
  result=await ProfileAwareRuntimeRegistrar(Ready(),composer,registry).register(profile(),services,handlers)
  assert result.pipeline_registered and not result.monitoring_mode
  assert registry.handlers==handlers
  assert composer.called
 asyncio.run(run())
