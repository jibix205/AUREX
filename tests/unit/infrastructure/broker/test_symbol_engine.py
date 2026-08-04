from aurex.core.enums import AssetClass
from aurex.infrastructure.broker import UniversalSymbolEngine


def test_normalizes_broker_decorations_and_gold_alias() -> None:
    engine = UniversalSymbolEngine()
    assert engine.canonicalize("XAUUSDm") == "XAUUSDC"
    assert engine.canonicalize("GOLD.pro") == "XAUUSDC"
    assert engine.canonicalize("BTCUSD.cash") == "BTCUSDC"
    assert engine.canonicalize("US30.cash") == "US30"


def test_classifies_assets_from_discovered_context() -> None:
    engine = UniversalSymbolEngine()
    assert engine.classify("XAUUSD", {"path": "Metals\\Gold"}) is AssetClass.METAL
    assert engine.classify("BTCUSD", {}) is AssetClass.CRYPTO
    assert engine.classify("EURUSD", {}) is AssetClass.FOREX
