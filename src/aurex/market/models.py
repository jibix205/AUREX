"""Normalized market-data and first-stage market-intelligence models."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aurex.core.enums import AssetClass


class Timeframe(StrEnum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"

    @property
    def seconds(self) -> int:
        return {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}[self.value]


class MarketActivity(StrEnum):
    ACTIVE = "active"
    QUIET = "quiet"
    UNAVAILABLE = "unavailable"


class MarketHealth(StrEnum):
    HEALTHY = "healthy"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    INVALID = "invalid"


class Tick(BaseModel):
    """Validated, normalized quote received from a broker/data provider."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    timestamp: datetime
    bid: Decimal = Field(gt=0)
    ask: Decimal = Field(gt=0)
    volume: Decimal = Field(default=Decimal("0"), ge=0)

    @model_validator(mode="after")
    def validate_spread(self) -> "Tick":
        if self.ask < self.bid:
            raise ValueError("Ask cannot be below bid.")
        return self

    @property
    def spread(self) -> Decimal:
        return self.ask - self.bid


class Candle(BaseModel):
    """Closed or in-progress OHLCV bar with UTC-aligned opening timestamp."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    timeframe: Timeframe
    open_time: datetime
    open: Decimal = Field(gt=0)
    high: Decimal = Field(gt=0)
    low: Decimal = Field(gt=0)
    close: Decimal = Field(gt=0)
    volume: Decimal = Field(default=Decimal("0"), ge=0)

    @model_validator(mode="after")
    def validate_ohlc(self) -> "Candle":
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close) or self.high < self.low:
            raise ValueError("Invalid OHLC range.")
        return self


class MarketIntelligenceSnapshot(BaseModel):
    """Non-strategic market availability and quality classification."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    observed_at: datetime
    asset_class: AssetClass
    market_available: bool
    session_open: bool
    continuous_market: bool
    health: MarketHealth
    activity: MarketActivity
    data_age_seconds: float | None = Field(default=None, ge=0)
    reason: str = ""
