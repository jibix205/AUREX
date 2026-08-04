"""Independent deterministic, explainable decision scoring components."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import MarketHealth, MarketIntelligenceSnapshot
from aurex.structure.models import StructureState, TrendState


@dataclass(frozen=True)
class ScoreComponent:
    """One bounded score and a user-facing reason."""
    name: str
    score: float
    explanation: str


class DecisionScorer(Protocol):
    """Replaceable component contract; scorers have no broker or execution access."""
    name: str
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent: ...


class StructureScorer:
    name = "structure_quality"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        state = context.get("structure")
        if not isinstance(state, StructureState):
            return ScoreComponent(self.name, 0.35, "Structure state is unavailable; confidence is reduced.")
        aligned = (proposal.direction.upper() == "BUY" and state.trend is TrendState.BULLISH) or (proposal.direction.upper() == "SELL" and state.trend is TrendState.BEARISH)
        if aligned:
            return ScoreComponent(self.name, min(1.0, 0.6 + state.confidence * 0.4), f"Market structure is {state.trend} with {state.confidence:.0%} confidence and aligns with the proposal.")
        if state.trend in {TrendState.NEUTRAL, TrendState.CONSOLIDATION}:
            return ScoreComponent(self.name, 0.45, f"Market structure is {state.trend}; directional confirmation is limited.")
        return ScoreComponent(self.name, 0.15, f"Market structure is {state.trend} and conflicts with the proposal direction.")


class LiquidityScorer:
    name = "liquidity_quality"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        state = context.get("structure")
        if not isinstance(state, StructureState):
            return ScoreComponent(self.name, 0.4, "Liquidity map is unavailable.")
        equal_areas = [area for area in state.liquidity if area.kind in {"equal_high", "equal_low"}]
        score = min(0.9, 0.5 + len(state.liquidity) * 0.03 + len(equal_areas) * 0.08)
        return ScoreComponent(self.name, score, f"Liquidity map contains {len(state.liquidity)} observed areas and {len(equal_areas)} equal-level areas.")


class MarketHealthScorer:
    name = "market_health_score"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        market = context.get("market")
        if not isinstance(market, MarketIntelligenceSnapshot):
            return ScoreComponent(self.name, 0.25, "Market health is unavailable.")
        scores = {MarketHealth.HEALTHY: 1.0, MarketHealth.STALE: 0.15, MarketHealth.UNAVAILABLE: 0.0, MarketHealth.INVALID: 0.0}
        score = scores[market.health]
        return ScoreComponent(self.name, score, f"Market data is {market.health}; data age is {market.data_age_seconds if market.data_age_seconds is not None else 'unknown'} seconds.")


class SessionScorer:
    name = "session_score"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        market = context.get("market")
        if not isinstance(market, MarketIntelligenceSnapshot):
            return ScoreComponent(self.name, 0.4, "Session state is unavailable.")
        score = 1.0 if market.continuous_market or market.session_open else 0.2
        return ScoreComponent(self.name, score, "Continuous market is available." if market.continuous_market else ("Broker session is reported open." if market.session_open else "Broker session availability is limited or closed."))


class SpreadScorer:
    name = "spread_score"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        spread, maximum = context.get("spread"), context.get("max_acceptable_spread")
        if not isinstance(spread, Decimal) or not isinstance(maximum, Decimal) or maximum <= 0:
            return ScoreComponent(self.name, 0.5, "Spread threshold is unavailable; a neutral score was applied.")
        ratio = spread / maximum
        score = max(0.0, min(1.0, 1 - float(ratio) + 0.2))
        return ScoreComponent(self.name, score, f"Current spread is {spread}; configured acceptable maximum is {maximum}.")


class VolatilityScorer:
    name = "volatility_score"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        value = context.get("volatility_score")
        if not isinstance(value, (float, int)):
            return ScoreComponent(self.name, 0.5, "Volatility classification is unavailable; a neutral score was applied.")
        score = max(0.0, min(1.0, float(value)))
        return ScoreComponent(self.name, score, f"Normalized volatility suitability is {score:.0%}.")


class RiskSuitabilityScorer:
    name = "risk_suitability_score"
    def score(self, proposal: TradeProposal, context: dict[str, object]) -> ScoreComponent:
        value = context.get("risk_suitability_score")
        score = max(0.0, min(1.0, float(value))) if isinstance(value, (float, int)) else 0.5
        return ScoreComponent(self.name, score, f"Risk suitability is {score:.0%}; this is evaluation context only, not risk approval.")
