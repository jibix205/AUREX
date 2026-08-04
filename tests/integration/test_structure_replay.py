import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import Candle, Timeframe
from aurex.observability import MetricsRegistry
from aurex.structure import MarketStructureEngine


def test_historical_candle_replay_emits_structure_and_liquidity_events(tmp_path: Path) -> None:
    async def scenario() -> None:
        db = SQLiteDatabase(tmp_path / "replay.db"); db.migrate()
        events: list[str] = []
        async def capture(event: object) -> None:
            events.append(str(getattr(event, "event_type")))
        bus = EventBus(); bus.subscribe("*", capture)
        engine = MarketStructureEngine(bus, KnowledgeBaseRepository(db), MetricsRegistry(), pivot_window=1)
        # Alternating pivots are a deterministic replay fixture, not a trading setup.
        values = [(2, 1, 1.5), (5, 2, 4), (3, 0.8, 1), (4, 1.5, 3.5), (2.5, 0.5, 1), (4.5, 2, 4)]
        for index, (high, low, close) in enumerate(values):
            await engine.process(Candle(symbol="XAUUSD", timeframe=Timeframe.M1,
                open_time=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index), open=Decimal(str(close)),
                high=Decimal(str(high)), low=Decimal(str(low)), close=Decimal(str(close)), volume=Decimal("1")), "demo")
        state = engine.state("XAUUSD", "M1")
        assert state is not None and state.liquidity
        assert "structure.updated" in events
        assert "liquidity.updated" in events
    asyncio.run(scenario())
