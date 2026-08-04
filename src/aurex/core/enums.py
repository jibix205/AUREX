"""Shared enums; values are storage- and API-safe strings."""

from enum import StrEnum


class OperatingMode(StrEnum):
    """Configured operating policy for an isolated account runtime."""

    OBSERVATION = "observation"
    PAPER_TRADING = "paper_trading"
    DEMO = "demo"
    LIVE = "live"
    REPLAY = "replay"
    BACKTEST = "backtest"
    OPTIMIZATION = "optimization"
    AI_LEARNING = "ai_learning"
    SIMULATION = "simulation"


class AssetClass(StrEnum):
    FOREX = "forex"
    METAL = "metal"
    INDEX = "index"
    COMMODITY = "commodity"
    ENERGY = "energy"
    CRYPTO = "crypto"
    STOCK = "stock"
    CFD = "cfd"
    UNKNOWN = "unknown"


class MarketRegime(StrEnum):
    TRENDING = "trending"
    RANGING = "ranging"
    HIGH_VOLATILITY = "high_volatility"
    LOW_VOLATILITY = "low_volatility"
    EXPANSION = "expansion"
    CONSOLIDATION = "consolidation"
    NEWS_IMPACT = "news_impact"
    SESSION_OVERLAP = "session_overlap"
    LOW_LIQUIDITY = "low_liquidity"
