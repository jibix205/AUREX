"""Broker-neutral risk inputs, policies, exposures, and immutable decisions."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field

from aurex.core.contracts.ai_decision import DecisionScores
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import MarketIntelligenceSnapshot, Timeframe
from aurex.structure.models import StructureState


class SizingMode(StrEnum):
    FIXED_LOT = "fixed_lot"
    FIXED_MONEY = "fixed_money"
    PERCENTAGE = "percentage"
    VOLATILITY_ADJUSTED = "volatility_adjusted"
    ATR_BASED = "atr_based"
    KELLY = "kelly"


class RiskPolicy(BaseModel):
    """Every limit is explicit and configuration-ready; no broker calls are required."""
    model_config = ConfigDict(frozen=True)
    sizing_mode: SizingMode = SizingMode.PERCENTAGE
    fixed_lot: Decimal = Decimal("0.01")
    fixed_risk_money: Decimal = Decimal("100")
    risk_per_trade_percent: Decimal = Decimal("1")
    max_daily_risk_percent: Decimal = Decimal("3")
    max_weekly_loss_percent: Decimal = Decimal("6")
    max_monthly_loss_percent: Decimal = Decimal("10")
    max_drawdown_percent: Decimal = Decimal("15")
    max_floating_drawdown_percent: Decimal = Decimal("8")
    max_positions: int = 5
    max_positions_per_symbol: int = 2
    max_positions_per_asset_class: int = 3
    max_correlation_exposure_percent: Decimal = Decimal("4")
    max_leverage_utilization_percent: Decimal = Decimal("70")
    min_free_margin: Decimal = Decimal("0")
    max_spread: Decimal | None = None
    require_healthy_market: bool = True
    require_open_session: bool = True
    require_news_allowed: bool = True
    require_schedule_allowed: bool = True
    kelly_enabled: bool = False


class ExistingPosition(BaseModel):
    model_config = ConfigDict(frozen=True)
    symbol: str
    asset_class: AssetClass
    strategy_id: str
    direction: str
    volume: Decimal
    exposure: Decimal
    correlation_group: str | None = None


class AccountRiskSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    account_id: str
    balance: Decimal = Field(gt=0)
    equity: Decimal = Field(gt=0)
    free_margin: Decimal = Field(ge=0)
    used_margin: Decimal = Field(ge=0)
    daily_risk_used_percent: Decimal = Field(ge=0)
    weekly_loss_percent: Decimal = Field(ge=0)
    monthly_loss_percent: Decimal = Field(ge=0)
    peak_equity: Decimal = Field(gt=0)
    floating_drawdown_percent: Decimal = Field(ge=0)
    leverage: Decimal | None = Field(default=None, gt=0)
    positions: tuple[ExistingPosition, ...] = ()


class RiskRequest(BaseModel):
    """A fully specified proposed opportunity, still not an execution request."""
    model_config = ConfigDict(frozen=True)
    proposal: TradeProposal
    timeframe: Timeframe
    entry_price: Decimal = Field(gt=0)
    stop_loss: Decimal = Field(gt=0)
    take_profit: Decimal = Field(gt=0)
    ai_decision: DecisionScores
    structure: StructureState | None = None
    market: MarketIntelligenceSnapshot | None = None
    symbol: SymbolCapabilities
    spread: Decimal = Field(ge=0)
    correlation_group: str | None = None
    news_allowed: bool = True
    schedule_allowed: bool = True
    volatility_factor: Decimal = Decimal("1")
    atr_distance: Decimal | None = None
    kelly_fraction: Decimal | None = None


class ExposureImpact(BaseModel):
    model_config = ConfigDict(frozen=True)
    total_exposure: Decimal
    symbol_exposure: Decimal
    asset_class_exposure: Decimal
    strategy_exposure: Decimal
    direction_exposure: Decimal
    correlation_exposure: Decimal


class RiskDecision(BaseModel):
    model_config = ConfigDict(frozen=True)
    decision_id: str
    timestamp: datetime
    approved: bool
    rejection_reasons: tuple[str, ...] = ()
    approved_risk_percent: Decimal = Decimal("0")
    approved_lot_size: Decimal | None = None
    validated_stop_loss: Decimal | None = None
    validated_take_profit: Decimal | None = None
    margin_estimate: Decimal | None = None
    exposure_impact: ExposureImpact | None = None
    explanation: str
