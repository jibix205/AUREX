"""Deterministic, transparent AI Decision Engine with no execution authority."""

from datetime import UTC, datetime
from time import perf_counter

from aurex.ai.scorers import (
    DecisionScorer,
    LiquidityScorer,
    MarketHealthScorer,
    RiskSuitabilityScorer,
    SessionScorer,
    SpreadScorer,
    StructureScorer,
    VolatilityScorer,
)
from aurex.core.contracts.ai_decision import DecisionScores, Recommendation
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class DeterministicAIDecisionEngine:
    """Combines independent explainable scores; it never authorizes or executes trades."""

    def __init__(self, events: EventBus, knowledge: KnowledgeBaseRepository, metrics: MetricsRegistry,
                 scorers: tuple[DecisionScorer, ...] | None = None) -> None:
        self._events, self._knowledge, self._metrics = events, knowledge, metrics
        self._scorers = scorers or (StructureScorer(), LiquidityScorer(), MarketHealthScorer(), SessionScorer(), SpreadScorer(), VolatilityScorer(), RiskSuitabilityScorer())

    async def evaluate(self, proposal: TradeProposal, context: dict[str, object]) -> DecisionScores:
        """Evaluate a supplied proposal using only normalized context from other modules."""
        started = perf_counter()
        components = {item.name: item for item in (scorer.score(proposal, context) for scorer in self._scorers)}
        score = lambda name: components[name].score
        confidence = sum(score(name) for name in components) / len(components)
        recommendation = Recommendation.STRONG if confidence >= .8 else Recommendation.ACCEPT if confidence >= .65 else Recommendation.WATCH if confidence >= .45 else Recommendation.REJECT
        accepted = recommendation in {Recommendation.STRONG, Recommendation.ACCEPT}
        explanation_map = {name: component.explanation for name, component in components.items()}
        explanation = " ".join(explanation_map.values())
        decision = DecisionScores(
            trade_confidence=confidence, entry_quality=(score("structure_quality") + score("spread_score") + score("market_health_score")) / 3,
            exit_quality=(score("structure_quality") + score("liquidity_quality")) / 2,
            structure_quality=score("structure_quality"), liquidity_quality=score("liquidity_quality"),
            market_health_score=score("market_health_score"), session_score=score("session_score"), spread_score=score("spread_score"),
            volatility_score=score("volatility_score"), risk_suitability_score=score("risk_suitability_score"),
            risk_score=1 - score("risk_suitability_score"), probability_score=confidence, recommendation=recommendation,
            accepted=accepted, explanation=explanation, component_explanations=explanation_map,
        )
        correlation_id = str(context.get("correlation_id") or new_correlation_id())
        now = datetime.now(UTC)
        payload = {"symbol": proposal.symbol, "timeframe": str(context.get("timeframe", "unknown")), "proposal_strategy": proposal.strategy_id,
                   "correlation_id": correlation_id, "decision": decision.model_dump(mode="json")}
        self._knowledge.upsert_knowledge("ai_decision", f"{proposal.symbol}:{now.isoformat()}", payload, now, context.get("account_id") if isinstance(context.get("account_id"), str) else None)
        self._metrics.increment("ai.decisions_completed")
        self._metrics.increment(f"ai.recommendation.{recommendation}")
        if not accepted:
            self._metrics.increment("ai.rejections")
        self._metrics.gauge("ai.confidence", confidence)
        for name, component in components.items():
            self._metrics.gauge(f"ai.score.{name}", component.score)
        self._metrics.gauge("ai.decision_latency_ms", (perf_counter() - started) * 1000)
        await self._events.publish(DomainEvent(event_id=new_correlation_id(), event_type=EventType.AI_DECISION_COMPLETED if accepted else EventType.AI_DECISION_REJECTED,
            occurred_at=now, correlation_id=correlation_id, account_id=context.get("account_id") if isinstance(context.get("account_id"), str) else None, payload=payload))
        await self._events.publish(DomainEvent(event_id=new_correlation_id(), event_type=EventType.AI_SCORE_UPDATED, occurred_at=now,
            correlation_id=correlation_id, account_id=context.get("account_id") if isinstance(context.get("account_id"), str) else None,
            payload={"symbol": proposal.symbol, "confidence": confidence, "recommendation": recommendation}))
        return decision
