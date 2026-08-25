"""Normalized broker capability models, independent of MT5 field names."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from aurex.core.enums import AssetClass


class ConnectionDiagnostics(BaseModel):
    """Connection health and terminal/platform facts for operator display."""

    model_config = ConfigDict(frozen=True)
    connected: bool
    latency_ms: float | None = Field(default=None, ge=0)
    platform: str | None = None
    platform_version: str | None = None
    trading_allowed: bool | None = None
    expert_trading_allowed: bool | None = None


class AccountCapabilities(BaseModel):
    """Normalized account capabilities and current account snapshot."""

    model_config = ConfigDict(frozen=True)
    account_number: str
    account_type: str | None = None
    currency: str
    leverage: int | None = Field(default=None, ge=1)
    margin_mode: str | None = None
    position_mode: str | None = None
    balance: Decimal | None = None
    equity: Decimal | None = None
    free_margin: Decimal | None = None
    margin_level: Decimal | None = None
    credit: Decimal | None = None
    trading_allowed: bool = False
    expert_trading_allowed: bool = False


class TradingSession(BaseModel):
    """A broker-provided schedule interval; days/times are retained verbatim."""

    model_config = ConfigDict(frozen=True)
    day_of_week: int = Field(ge=0, le=6)
    start: str
    end: str
    source: str = "broker"


class SymbolCapabilities(BaseModel):
    """Canonical instrument with execution-relevant broker specification."""

    model_config = ConfigDict(frozen=True)
    canonical_symbol: str
    broker_symbol: str
    asset_class: AssetClass
    contract_size: Decimal | None = None
    tick_size: Decimal | None = None
    tick_value: Decimal | None = None
    digits: int | None = Field(default=None, ge=0)
    point: Decimal | None = None
    min_volume: Decimal | None = None
    max_volume: Decimal | None = None
    volume_step: Decimal | None = None
    stops_level: int | None = Field(default=None, ge=0)
    freeze_level: int | None = Field(default=None, ge=0)
    margin_initial: Decimal | None = None
    margin_maintenance: Decimal | None = None
    swap_long: Decimal | None = None
    swap_short: Decimal | None = None
    commission: Decimal | None = None
    execution_mode: str | None = None
    trading_allowed: bool = False
    sessions: list[TradingSession] = Field(default_factory=list)
    continuous_market: bool = False


class BrokerCapabilityReport(BaseModel):
    """Complete discovered capability snapshot retained as operational knowledge."""

    model_config = ConfigDict(frozen=True)
    report_id: str
    discovered_at: datetime
    broker_name: str
    broker_server: str
    broker_version: str | None = None
    connection: ConnectionDiagnostics
    account: AccountCapabilities
    symbols: list[SymbolCapabilities]
