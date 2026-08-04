"""Broker-neutral structural and institutional market observation models."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from aurex.market.models import Timeframe


class TrendState(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    TRANSITION = "transition"
    CONSOLIDATION = "consolidation"


class SwingKind(StrEnum):
    HIGH = "high"
    LOW = "low"


class SwingScope(StrEnum):
    INTERNAL = "internal"
    EXTERNAL = "external"


class Swing(BaseModel):
    """Confirmed pivot; never a prediction and never an entry instruction."""

    model_config = ConfigDict(frozen=True)
    kind: SwingKind
    scope: SwingScope
    price: Decimal = Field(gt=0)
    timestamp: datetime
    label: str


class LiquidityArea(BaseModel):
    """Observed concentration or sweep-relevant area, not a trading signal."""

    model_config = ConfigDict(frozen=True)
    kind: str
    price: Decimal = Field(gt=0)
    timestamp: datetime
    scope: SwingScope


class StructureState(BaseModel):
    """Latest queryable structure state for one canonical symbol and timeframe."""

    model_config = ConfigDict(frozen=True)
    symbol: str
    timeframe: Timeframe
    updated_at: datetime
    trend: TrendState = TrendState.NEUTRAL
    confidence: float = Field(default=0, ge=0, le=1)
    last_swing_high: Swing | None = None
    last_swing_low: Swing | None = None
    internal_swings: tuple[Swing, ...] = ()
    external_swings: tuple[Swing, ...] = ()
    liquidity: tuple[LiquidityArea, ...] = ()
    dealing_range_high: Decimal | None = None
    dealing_range_low: Decimal | None = None
    equilibrium: Decimal | None = None
    price_zone: str = "unknown"
