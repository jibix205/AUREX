"""First-stage availability, freshness, session, and activity classification."""

from datetime import datetime

from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Tick


class MarketIntelligenceEngine:
    """Produces non-strategic, broker-aware health classifications."""

    def __init__(self, stale_after_seconds: float = 30.0) -> None:
        self._stale_after_seconds = stale_after_seconds

    def classify(self, symbol: str, now: datetime, tick: Tick | None, metadata: SymbolCapabilities | None) -> MarketIntelligenceSnapshot:
        """Classify an instrument from cache state and broker capability metadata."""
        asset_class = metadata.asset_class if metadata else AssetClass.UNKNOWN
        continuous = metadata.continuous_market if metadata else False
        session_open = continuous or bool(metadata and metadata.sessions)
        if tick is None:
            return MarketIntelligenceSnapshot(symbol=symbol, observed_at=now, asset_class=asset_class, market_available=False,
                session_open=session_open, continuous_market=continuous, health=MarketHealth.UNAVAILABLE,
                activity=MarketActivity.UNAVAILABLE, reason="no_valid_tick")
        age = max(0.0, (now - tick.timestamp).total_seconds())
        health = MarketHealth.STALE if age > self._stale_after_seconds else MarketHealth.HEALTHY
        return MarketIntelligenceSnapshot(symbol=symbol, observed_at=now, asset_class=asset_class,
            market_available=health is MarketHealth.HEALTHY, session_open=session_open, continuous_market=continuous,
            health=health, activity=MarketActivity.ACTIVE if health is MarketHealth.HEALTHY else MarketActivity.QUIET,
            data_age_seconds=age, reason="" if health is MarketHealth.HEALTHY else "tick_stale")
