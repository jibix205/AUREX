"""Canonical symbol resolution without hardcoded broker display names."""

import re
from collections.abc import Mapping

from aurex.core.enums import AssetClass


class UniversalSymbolEngine:
    """Normalizes discovered broker symbols while preserving originals for execution."""

    _ALIASES = {"GOLD": "XAUUSDC", "XAU": "XAUUSDC", "XAUUSD": "XAUUSDC", "BTCUSD": "BTCUSDC"}

    def canonicalize(self, broker_symbol: str) -> str:
        """Strip common broker decorations and apply only well-known semantic aliases."""
        normalized = re.sub(r"[^A-Z0-9]", "", broker_symbol.upper())
        normalized = re.sub(r"(PRO|CASH|MINI|MICRO|CENT|M)$", "", normalized)
        return self._ALIASES.get(normalized, normalized)

    def classify(self, canonical_symbol: str, raw: Mapping[str, object]) -> AssetClass:
        """Classify from discovered metadata where possible, then conservative symbol patterns."""
        path = str(raw.get("path", "")).upper()
        if "CRYPTO" in path or canonical_symbol.startswith(("BTC", "ETH", "SOL", "XRP")):
            return AssetClass.CRYPTO
        if "METAL" in path or canonical_symbol.startswith(("XAU", "XAG", "XPT", "XPD")):
            return AssetClass.METAL
        if "INDEX" in path or canonical_symbol.startswith(("US30", "NAS", "GER", "SPX", "UK")):
            return AssetClass.INDEX
        if "ENER" in path or canonical_symbol.startswith(("WTI", "BRENT", "NG")):
            return AssetClass.ENERGY
        if re.fullmatch(r"[A-Z]{6}", canonical_symbol):
            return AssetClass.FOREX
        if "STOCK" in path or "EQUITY" in path:
            return AssetClass.STOCK
        if "COMMOD" in path:
            return AssetClass.COMMODITY
        return AssetClass.CFD

    @staticmethod
    def is_continuous(asset_class: AssetClass, sessions: list[object]) -> bool:
        """Crypto is continuously tradable only when no broker session limits are supplied."""
        return asset_class is AssetClass.CRYPTO and not sessions
