import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aurex.core.enums import AssetClass
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot
from aurex.observability import MetricsRegistry
from aurex.risk import InstitutionalRiskEngine, RiskPolicy
from tests.unit.risk.test_sizing import account, request


def test_risk_engine_approves_valid_request_and_publishes(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "risk.db"); db.migrate(); events: list[str] = []
        async def capture(event: object) -> None: events.append(str(getattr(event, "event_type")))
        bus = EventBus(); bus.subscribe("*", capture)
        item = request().model_copy(update={"market": MarketIntelligenceSnapshot(symbol="EURUSD", observed_at=datetime.now(UTC), asset_class=AssetClass.FOREX, market_available=True, session_open=True, continuous_market=False, health=MarketHealth.HEALTHY, activity=MarketActivity.ACTIVE)})
        decision = await InstitutionalRiskEngine(bus, KnowledgeBaseRepository(db), MetricsRegistry()).evaluate(item, account(), RiskPolicy())
        assert decision.approved
        assert decision.approved_lot_size == Decimal("0.10")
        assert "risk.approved" in events and "exposure.updated" in events
    asyncio.run(scenario())


def test_risk_engine_rejects_drawdown_spread_and_broker_stop(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "risk.db"); db.migrate()
        item = request().model_copy(update={"spread": Decimal("1"), "stop_loss": Decimal("1.19999")})
        bad_account = account().model_copy(update={"equity": Decimal("8000")})
        decision = await InstitutionalRiskEngine(EventBus(), KnowledgeBaseRepository(db), MetricsRegistry()).evaluate(item, bad_account, RiskPolicy(max_spread=Decimal(".01"), max_drawdown_percent=Decimal("10")))
        assert not decision.approved
        assert "max_account_drawdown" in decision.rejection_reasons
        assert "spread_limit" in decision.rejection_reasons
    asyncio.run(scenario())


def test_risk_engine_estimates_margin_from_account_leverage(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "risk.db"); db.migrate()
        item = request().model_copy(update={
            "symbol": request().symbol.model_copy(update={"contract_size": Decimal("100000")})
        })
        leveraged = account().model_copy(update={"leverage": Decimal("2000")})
        decision = await InstitutionalRiskEngine(
            EventBus(), KnowledgeBaseRepository(db), MetricsRegistry()
        ).evaluate(item, leveraged, RiskPolicy())
        assert decision.margin_estimate == Decimal("6.00")

    asyncio.run(scenario())
