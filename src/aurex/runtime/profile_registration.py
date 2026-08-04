"""Readiness-gated profile service registration; monitoring remains safe when unready."""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from aurex.runtime.plugins import RuntimeStrategyConfiguration


TRADING_HANDLER_IDS = frozenset(
    {
        "strategy_cycle",
        "strategy_pipeline",
        "trading_pipeline",
    }
)


@dataclass(frozen=True)
class ProfileRegistrationResult:
 pipeline_registered: bool
 reasons: tuple[str, ...]
 monitoring_mode: bool = True
 plugin_report: object | None = None


class ProfileAwareRuntimeRegistrar:
 def __init__(self,account_risk_provider,profile_composer,service_registry):
  self.account_risk_provider,self.profile_composer,self.service_registry=account_risk_provider,profile_composer,service_registry

 async def register(self,profile,services,handlers):
  base_reasons = list(self._base_profile_reasons(profile))
  if base_reasons:
   self._register_monitoring(handlers)
   return ProfileRegistrationResult(False,tuple(base_reasons))

  readiness=await self.account_risk_provider.readiness(profile.account_id)
  if not readiness.ready:
   self._register_monitoring(handlers)
   return ProfileRegistrationResult(False,tuple(readiness.missing_fields))

  reasons = list(self._profile_reasons(profile))
  if reasons:
   self._register_monitoring(handlers)
   return ProfileRegistrationResult(False,tuple(reasons))

  symbol_reasons = tuple(self._symbol_reasons(profile, services))
  if symbol_reasons:
   self._register_monitoring(handlers)
   return ProfileRegistrationResult(False, symbol_reasons)

  plugin_report = await self._discover_plugins(profile, services)
  enabled_plugins = tuple(getattr(plugin_report, "enabled", ()) or getattr(profile, "enabled_strategy_plugins", ()))
  if not enabled_plugins:
   self._register_monitoring(handlers)
   return ProfileRegistrationResult(False, ("no_enabled_strategy_plugins",), plugin_report=plugin_report)

  await self.profile_composer.compose(profile,services)
  self._register_all(handlers)
  return ProfileRegistrationResult(True,(),False,plugin_report)

 def _profile_reasons(self, profile) -> tuple[str, ...]:
  reasons: list[str] = []
  if getattr(profile, "runtime_mode", None) not in {"paper", "demo", "live"}:
   reasons.append("runtime_mode_invalid")
  if not getattr(profile, "account_id", ""):
   reasons.append("account_id_missing")
  if not getattr(profile, "enabled_symbols", ()):
   reasons.append("symbols_unavailable")
  if not getattr(profile, "enabled_timeframes", ()):
   reasons.append("timeframes_missing")
  return tuple(reasons)

 def _base_profile_reasons(self, profile) -> tuple[str, ...]:
  if profile is None:
   return ("profile_missing",)
  if not getattr(profile, "account_id", ""):
   return ("account_id_missing",)
  return ()

 def _symbol_reasons(self, profile, services) -> tuple[str, ...]:
  provider = getattr(services, "symbol_provider", None)
  if provider is None:
   provider = getattr(services, "symbols", None)
  if provider is None:
   return ()
  symbols = tuple(getattr(profile, "enabled_symbols", ()))
  if hasattr(provider, "symbols_available"):
   return () if provider.symbols_available(symbols) else ("symbols_unavailable",)
  if hasattr(provider, "available_symbols"):
   available = set(provider.available_symbols())
   missing = tuple(symbol for symbol in symbols if symbol not in available)
   return tuple(f"symbol_unavailable:{symbol}" for symbol in missing)
  return ()

 async def _discover_plugins(self, profile, services):
  plugin_service = getattr(services, "plugin_service", None)
  if plugin_service is None:
   return None
  config=RuntimeStrategyConfiguration(enabled_strategies=profile.enabled_strategy_plugins,disabled_strategies=profile.disabled_strategies,priority_overrides=profile.strategy_priority_overrides,maximum_enabled_strategies=profile.maximum_enabled_strategies,default_strategy_state=profile.default_strategy_state)
  return await plugin_service.load(config)

 def _register_monitoring(self, handlers) -> None:
  if self.service_registry is None:
   return
  if isinstance(handlers, Mapping):
   monitoring = {key: value for key, value in handlers.items() if key not in TRADING_HANDLER_IDS}
  else:
   monitoring = handlers
  if monitoring:
   self.service_registry.register(monitoring)

 def _register_all(self, handlers) -> None:
  if self.service_registry is not None:
   self.service_registry.register(handlers)
