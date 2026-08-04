import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import Candle, Timeframe
from aurex.observability import MetricsRegistry
from aurex.structure import MarketStructureEngine, TrendState


def candle(index: int, high: str, low: str, close: str = "2") -> Candle:
    return Candle(symbol="EURUSD", timeframe=Timeframe.M1, open_time=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index),
                  open=Decimal("2"), high=Decimal(high), low=Decimal(low), close=Decimal(close), volume=Decimal("1"))


def test_requires_strictly_ordered_completed_candles(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "structure.db"); db.migrate()
        engine = MarketStructureEngine(EventBus(), KnowledgeBaseRepository(db), MetricsRegistry(), pivot_window=1)
        await engine.process(candle(0, "2", "1"))
        with pytest.raises(ValueError):
            await engine.process(candle(0, "3", "1"))
    asyncio.run(scenario())


def test_confirms_swing_high_and_low_and_persists_state(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "structure.db"); db.migrate()
        engine = MarketStructureEngine(EventBus(), KnowledgeBaseRepository(db), MetricsRegistry(), pivot_window=1)
        for item in [candle(0, "2", "1"), candle(1, "4", "2"), candle(2, "3", "0.5"), candle(3, "3.5", "1")]:
            state = await engine.process(item, "account")
        assert state.last_swing_high is not None
        assert state.last_swing_low is not None
        assert state.confidence > 0
        assert state.trend in {TrendState.NEUTRAL, TrendState.TRANSITION, TrendState.BULLISH, TrendState.BEARISH}
        assert KnowledgeBaseRepository(db).get_knowledge("market_structure", "EURUSD:M1", "account") is not None
    asyncio.run(scenario())
