"""Immutable normalized execution, order, fill, and position models."""
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from aurex.core.contracts.ai_decision import DecisionScores
from aurex.core.contracts.strategy import TradeProposal
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import MarketIntelligenceSnapshot
from aurex.risk.models import RiskDecision


class OrderType(StrEnum):
    BUY = "buy"; SELL = "sell"; BUY_LIMIT = "buy_limit"; SELL_LIMIT = "sell_limit"; BUY_STOP = "buy_stop"; SELL_STOP = "sell_stop"

class ExecutionStatus(StrEnum):
    PENDING = "pending"; OPEN = "open"; PARTIAL = "partial"; CLOSED = "closed"; CANCELLED = "cancelled"; REJECTED = "rejected"; FAILED = "failed"

class ExecutionError(StrEnum):
    AI_NOT_ACCEPTED = "ai_not_accepted"
    RISK_NOT_APPROVED = "risk_not_approved"
    BROKER_DISCONNECTED = "broker_disconnected"
    SYMBOL_INVALID = "symbol_invalid"
    MARKET_UNAVAILABLE = "market_unavailable"
    SESSION_CLOSED = "session_closed"
    TRADING_NOT_ALLOWED = "trading_not_allowed"
    VOLUME_INVALID = "volume_invalid"
    PRICE_INVALID = "price_invalid"
    BROKER_REJECTED = "broker_rejected"
    KILL_SWITCH_ACTIVE = "kill_switch_active"
    ACCOUNT_IDENTITY_UNVERIFIED = "account_identity_unverified"
    ACCOUNT_IDENTITY_MISMATCH = "account_identity_mismatch"
    RECONCILIATION_BARRIER = "reconciliation_barrier"
    DUPLICATE_REQUEST = "duplicate_request"
    TRADE_NOT_ALLOWED = "trade_not_allowed"
    EXPERT_TRADING_NOT_ALLOWED = "expert_trading_not_allowed"

class FillInformation(BaseModel):
    model_config = ConfigDict(frozen=True)
    price: Decimal = Field(gt=0); volume: Decimal = Field(gt=0); filled_at: datetime

class ExecutionRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    request_id: str; account_id: str; proposal: TradeProposal; ai_decision: DecisionScores; risk_decision: RiskDecision
    symbol: SymbolCapabilities; market: MarketIntelligenceSnapshot; order_type: OrderType
    requested_price: Decimal | None = Field(default=None, gt=0)
    correlation_id: str

class ExecutionResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    execution_id: str; status: ExecutionStatus; timestamp: datetime; order_id: str | None = None; position_id: str | None = None
    fill: FillInformation | None = None; latency_ms: float = Field(ge=0); broker_response: dict[str, object] = Field(default_factory=dict)
    error: ExecutionError | None = None; explanation: str = ""

class PositionSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    position_id: str; account_id: str; symbol: str; strategy_id: str; direction: str; volume: Decimal; entry_price: Decimal
    stop_loss: Decimal | None = None; take_profit: Decimal | None = None; status: ExecutionStatus; opened_at: datetime; updated_at: datetime

class OrderSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    order_id: str; account_id: str; symbol: str; strategy_id: str; order_type: OrderType; volume: Decimal; price: Decimal | None
    stop_loss: Decimal | None = None; take_profit: Decimal | None = None; status: ExecutionStatus; created_at: datetime; updated_at: datetime
