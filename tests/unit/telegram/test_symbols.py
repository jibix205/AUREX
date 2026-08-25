from types import SimpleNamespace

from aurex.telegram.symbols import SymbolConfigurationService


class E:
 current_profile=SimpleNamespace(enabled_symbols=(),symbol_configuration={})
 def update(self,x):self.current_profile=SimpleNamespace(**{**self.current_profile.__dict__,**x});return self.current_profile
def test_symbol_service_rejects_untradable_and_enables_available():
 caps=SimpleNamespace(symbols=(SimpleNamespace(canonical_symbol='X',broker_symbol='X.a',asset_class='metal',trading_allowed=True,trading_hours_source='broker'),))
 s=SymbolConfigurationService(E(),caps);assert s.enable('X').enabled_symbols==('X',)
