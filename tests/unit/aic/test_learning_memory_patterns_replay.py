import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from aurex.aic.learning import TradeLearningEngine
from aurex.aic.memory import IntelligenceMemoryEngine, MemoryQuery
from aurex.aic.models import PatternKind, TradeIntelligenceRecord
from aurex.aic.patterns import PatternDatabase
from aurex.aic.replay import TradeReplayEngine
from aurex.aic.runtime import AICRuntime
from aurex.aic.storage import AICStorage
from aurex.market.models import Timeframe


def record(trade_id="trade-1", profit=Decimal(12)):
    now = datetime.now(UTC)
    return TradeIntelligenceRecord(
        trade_id=trade_id,
        account_id="account",
        symbol="XAUUSDC",
        broker="Broker",
        strategy="gold_trend",
        timeframe=Timeframe.M5,
        opened_at=now - timedelta(minutes=20),
        closed_at=now,
        entry=Decimal(2000),
        exit=Decimal(2006),
        volume=Decimal("0.02"),
        direction="buy",
        stop_loss=Decimal(1997),
        take_profit=Decimal(2006),
        profit=profit,
        reward_risk=Decimal(2),
        session="London",
        pattern=PatternKind.TREND_CONTINUATION,
        confidence=82,
        outcome="win" if profit > 0 else "loss",
    )


def test_learning_pattern_memory_and_replay_are_durable(tmp_path, knowledge):
    storage = AICStorage(tmp_path / "aic")
    storage.initialize()
    patterns = PatternDatabase(knowledge)
    learning = TradeLearningEngine(knowledge, storage, patterns)
    learning.store(record())
    learning.store(record("trade-2", Decimal(-5)))
    assert learning.get("trade-1", "account").profit == Decimal(12)

    memory = IntelligenceMemoryEngine(knowledge, storage.root)
    assert len(memory.gold_trades("account")) == 2
    assert len(memory.search(MemoryQuery(account_id="account", outcome="win"))) == 1
    stats = patterns.statistics("account")
    assert stats[0].trades == 2 and stats[0].win_rate == 0.5

    replay = TradeReplayEngine(storage, knowledge).build(record())
    assert [item.event_type for item in replay.timeline] == ["before_entry", "entry", "exit"]
    assert (storage.root / "replays" / "trade-1.json").is_file()


def test_runtime_recovers_existing_aurex_positions(tmp_path, knowledge):
    class Broker:
        async def positions(self, account_id):
            return [{
                "ticket": 123,
                "symbol": "XAUUSDm",
                "comment": "AUREX-test",
                "time": int(datetime.now(UTC).timestamp()),
                "price_open": 2000,
                "volume": 0.02,
                "type": 0,
                "sl": 1995,
                "tp": 2010,
            }]

    storage = AICStorage(tmp_path / "aic")
    storage.initialize()
    patterns = PatternDatabase(knowledge)
    learning = TradeLearningEngine(knowledge, storage, patterns)
    runtime = AICRuntime(
        storage=storage,
        capture=None,
        vision=None,
        institutional=None,
        patterns=patterns,
        learning=learning,
        memory=IntelligenceMemoryEngine(knowledge, storage.root),
        replay=None,
        reports=None,
        improvement=None,
        broker=Broker(),
        profile=SimpleNamespace(
            account_id="account",
            symbol_configuration={"XAUUSDC": {"broker_symbol": "XAUUSDm"}},
        ),
        broker_name="Broker",
        logger=logging.getLogger("test.aic"),
    )
    asyncio.run(runtime.recover_open_positions())
    assert runtime._position_trades == {"123": "123"}
    assert learning.get("123", "account").symbol == "XAUUSDC"
