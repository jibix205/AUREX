import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aurex.ai import DeterministicAIDecisionEngine
from aurex.core.contracts.ai_decision import Recommendation
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.enums import AssetClass
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.observability import MetricsRegistry
from aurex.structure.models import StructureState, TrendState


def context() -> dict[str, object]:
    return {
        "account_id": "demo", "timeframe": Timeframe.M15.value, "correlation_id": "test-correlation",
        "structure": StructureState(symbol="XAUUSD", timeframe=Timeframe.M15, updated_at=datetime.now(UTC), trend=TrendState.BULLISH, confidence=.9),
        "market": MarketIntelligenceSnapshot(symbol="XAUUSD", observed_at=datetime.now(UTC), asset_class=AssetClass.METAL,
            market_available=True, session_open=True, continuous_market=False, health=MarketHealth.HEALTHY, activity=MarketActivity.ACTIVE, data_age_seconds=.1),
        "spread": Decimal("0.1"), "max_acceptable_spread": Decimal("0.5"), "volatility_score": .8, "risk_suitability_score": .8,
    }


def test_deterministic_scores_are_explainable_and_repeatable(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "ai.db"); db.migrate()
        engine = DeterministicAIDecisionEngine(EventBus(), KnowledgeBaseRepository(db), MetricsRegistry())
        proposal = TradeProposal(strategy_id="test", symbol="XAUUSD", direction="BUY", rationale="test", confidence_hint=.5)
        first, second = await engine.evaluate(proposal, context()), await engine.evaluate(proposal, context())
        assert first.recommendation in {Recommendation.ACCEPT, Recommendation.STRONG}
        assert first.trade_confidence == second.trade_confidence
        assert "structure_quality" in first.component_explanations
        assert "bullish" in first.explanation
    asyncio.run(scenario())


def test_conflicting_structure_reduces_recommendation(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "ai.db"); db.migrate()
        engine = DeterministicAIDecisionEngine(EventBus(), KnowledgeBaseRepository(db), MetricsRegistry())
        proposal = TradeProposal(strategy_id="test", symbol="XAUUSD", direction="SELL", rationale="test", confidence_hint=.5)
        result = await engine.evaluate(proposal, context())
        assert result.structure_quality == .15
        assert "conflicts" in result.component_explanations["structure_quality"]
    asyncio.run(scenario())
