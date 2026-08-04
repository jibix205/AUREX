from datetime import UTC, datetime
from decimal import Decimal

from aurex.aic.learning import TradeLearningEngine
from aurex.aic.memory import IntelligenceMemoryEngine
from aurex.aic.models import PatternKind, TradeIntelligenceRecord
from aurex.aic.patterns import PatternDatabase
from aurex.aic.reporting import IntelligenceReportEngine
from aurex.aic.self_improvement import SelfImprovementEngine
from aurex.aic.storage import AICStorage
from aurex.aic.telegram import TelegramIntelligenceService, intelligence_menu
from aurex.market.models import Timeframe


def test_reports_self_improvement_and_telegram_cards(tmp_path, knowledge):
    storage = AICStorage(tmp_path / "aic")
    storage.initialize()
    patterns = PatternDatabase(knowledge)
    learning = TradeLearningEngine(knowledge, storage, patterns)
    now = datetime.now(UTC)
    for index, profit in enumerate((Decimal(10), Decimal(-4))):
        learning.store(
            TradeIntelligenceRecord(
                trade_id=f"trade-{index}",
                account_id="account",
                symbol="BTCUSDC",
                broker="Broker",
                strategy="btc_momentum",
                timeframe=Timeframe.M1,
                opened_at=now,
                closed_at=now,
                entry=Decimal(60000),
                profit=profit,
                reward_risk=Decimal("0.8") if profit < 0 else Decimal(2),
                session="New York",
                pattern=PatternKind.BREAKOUT,
                confidence=55 if profit < 0 else 80,
                outcome="loss" if profit < 0 else "win",
            )
        )
    memory = IntelligenceMemoryEngine(knowledge, storage.root)
    reports = IntelligenceReportEngine(memory, storage, knowledge)
    daily = reports.generate("daily", "account", now)
    assert daily.trades == 2 and daily.net_profit == Decimal(6)
    assert len(reports.generate_all("account", now)) == 5
    review = SelfImprovementEngine(memory, storage, knowledge).analyze_day("account", now)
    assert review.winners == 1 and review.losers == 1
    service = TelegramIntelligenceService(None, memory, patterns, None, reports)
    assert "<b>AUREX" in service.memory_page("account")
    assert "Breakout" in service.pattern_page("account")
    assert intelligence_menu()["inline_keyboard"]
