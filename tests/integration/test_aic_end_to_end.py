import asyncio
from datetime import UTC, datetime
from decimal import Decimal

from aurex.aic.capture import ChartCaptureEngine
from aurex.aic.confidence import AICConfidenceEngine
from aurex.aic.institutional import InstitutionalAnalysisEngine
from aurex.aic.learning import TradeLearningEngine
from aurex.aic.memory import IntelligenceMemoryEngine
from aurex.aic.models import ChartPhase, TradeIntelligenceRecord
from aurex.aic.patterns import PatternDatabase
from aurex.aic.replay import TradeReplayEngine
from aurex.aic.reporting import IntelligenceReportEngine
from aurex.aic.storage import AICStorage
from aurex.aic.vision import VisionEngine
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.market.models import Timeframe


def test_chart_to_vision_to_learning_to_report_pipeline(tmp_path, candles):
    async def run():
        database = SQLiteDatabase(tmp_path / "aic.db")
        database.migrate()
        knowledge = KnowledgeBaseRepository(database)
        storage = AICStorage(tmp_path / "aic")
        storage.initialize()

        async def provider(symbol, timeframe, count):
            return tuple(item.model_copy(update={"timeframe": timeframe}) for item in candles[-count:])

        artifact = await ChartCaptureEngine(storage, provider, knowledge).capture(
            trade_id="e2e",
            account_id="account",
            broker="Broker",
            strategy="gold_trend",
            symbol="XAUUSDC",
            timeframe=Timeframe.M5,
            phase=ChartPhase.BEFORE,
        )
        vision = VisionEngine(storage, knowledge).analyze(artifact)
        analysis = InstitutionalAnalysisEngine(AICConfidenceEngine(), knowledge).analyze(
            trade_id="e2e",
            account_id="account",
            vision=vision,
            entry=Decimal(2000),
            stop_loss=Decimal(1995),
        )
        patterns = PatternDatabase(knowledge)
        record = TradeIntelligenceRecord(
            trade_id="e2e",
            account_id="account",
            symbol="XAUUSDC",
            broker="Broker",
            strategy="gold_trend",
            timeframe=Timeframe.M5,
            opened_at=datetime.now(UTC),
            closed_at=datetime.now(UTC),
            entry=Decimal(2000),
            profit=Decimal(10),
            pattern=patterns.classify(vision),
            confidence=analysis.confidence_score,
            chart_before=(artifact.path,),
            outcome="win",
        )
        TradeLearningEngine(knowledge, storage, patterns).store(record)
        memory = IntelligenceMemoryEngine(knowledge, storage.root)
        assert memory.search(__import__("aurex.aic.memory", fromlist=["MemoryQuery"]).MemoryQuery(account_id="account"))
        assert TradeReplayEngine(storage, knowledge).build(record).timeline
        assert IntelligenceReportEngine(memory, storage, knowledge).generate("daily", "account").trades == 1

    asyncio.run(run())
