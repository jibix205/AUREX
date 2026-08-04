"""Plugin contract for independent strategy implementations."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field


class StrategyContext(BaseModel):
    """Read-only normalized market context delivered to a strategy plugin."""

    evaluation_time: datetime
    profile_name: str
    enabled_symbols: list[str]
    market_state: dict[str, str] = Field(default_factory=dict)
    market_data: object | None = None


class TradeProposal(BaseModel):
    """A proposed trade, not an executable order.

    All proposals must be ranked, filtered, risk-approved, and execution-validated
    by central services before any broker adapter receives an order request.
    """

    strategy_id: str
    symbol: str
    direction: str
    rationale: str
    confidence_hint: float = Field(ge=0, le=1)
    correlation_id: str | None = None
    timestamp: datetime | None = None
    timeframe: str | None = None
    entry_price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


@runtime_checkable
class StrategyPlugin(Protocol):
    """Common interface for dynamically loaded strategy plugins."""

    @property
    def strategy_id(self) -> str:
        """Return a unique, configuration-addressable strategy identifier."""

    async def initialize(self, configuration: dict[str, object]) -> None:
        """Initialize the strategy with its isolated configuration."""

    async def evaluate(self, context: StrategyContext) -> list[TradeProposal]:
        """Return zero or more proposals without placing or modifying trades."""

    async def shutdown(self) -> None:
        """Release strategy resources when disabled or application stops."""
