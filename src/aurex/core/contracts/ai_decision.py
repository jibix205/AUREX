"""Replaceable AI decision/scoring contract.

The first implementation will be deterministic. A trained model can later replace
it without changes to strategy, risk, or execution consumers.
"""

from typing import Protocol, runtime_checkable

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from aurex.core.contracts.strategy import TradeProposal
from aurex.core.enums import MarketRegime


class Recommendation(StrEnum):
    """Transparent evaluation outcome; not an execution authorization."""

    STRONG = "strong"
    ACCEPT = "accept"
    WATCH = "watch"
    REJECT = "reject"


class DecisionScores(BaseModel):
    """Stable normalized scoring output from deterministic or ML implementations."""

    model_config = ConfigDict(frozen=True)

    trade_confidence: float = Field(ge=0, le=1)
    entry_quality: float = Field(ge=0, le=1)
    exit_quality: float = Field(ge=0, le=1)
    structure_quality: float = Field(ge=0, le=1)
    liquidity_quality: float = Field(ge=0, le=1)
    market_health_score: float = Field(ge=0, le=1)
    session_score: float = Field(ge=0, le=1)
    spread_score: float = Field(ge=0, le=1)
    volatility_score: float = Field(ge=0, le=1)
    risk_suitability_score: float = Field(ge=0, le=1)
    risk_score: float = Field(ge=0, le=1)
    probability_score: float = Field(ge=0, le=1)
    rank: int = Field(default=1, ge=1)
    market_classification: list[MarketRegime] = Field(default_factory=list)
    recommendation: Recommendation
    accepted: bool
    explanation: str
    component_explanations: dict[str, str] = Field(default_factory=dict)

@runtime_checkable
class AIDecisionEngine(Protocol):
    """Scores, ranks, and filters proposals through a replaceable implementation."""

    async def evaluate(self, proposal: TradeProposal, context: dict[str, object]) -> DecisionScores:
        """Produce a deterministic or model-based decision without execution side effects."""
