import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aurex.execution import ExecutionRequest, OrderType
from aurex.core.contracts.ai_decision import DecisionScores, Recommendation
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.notifications import NotificationSubscriber
from aurex.observability import MetricsRegistry
from aurex.paper_validation import PaperTrade
from aurex.risk import AccountRiskSnapshot, InstitutionalRiskEngine, RiskPolicy, RiskRequest
from aurex.runtime.paper_runtime import PaperTradingRuntimeComposer


class Broker:
    def __init__(self):
        self.place_order_calls = 0

    @property
    def is_connected(self):
        return True

    async def place_order(self, request):
        self.place_order_calls += 1
        return {"accepted": False, "message": "paper runtime must not call broker placement"}

    async def modify_position(self, *args):
        return {"accepted": True}

    async def close_position(self, *args):
        return {"accepted": True}

    async def cancel_order(self, *args):
        return {"accepted": True}

    async def positions(self, *args):
        return []

    async def orders(self, *args):
        return []


class Sender:
    def __init__(self):
        self.messages = []

    async def send(self, message):
        self.messages.append(message)


class Formatter:
    def format(self, event):
        return f"{event.event_type}:{event.correlation_id}"


def risk_request() -> RiskRequest:
    decision = DecisionScores(
        trade_confidence=0.8,
        entry_quality=0.8,
        exit_quality=0.8,
        structure_quality=0.8,
        liquidity_quality=0.8,
        market_health_score=1,
        session_score=1,
        spread_score=1,
        volatility_score=0.8,
        risk_suitability_score=0.8,
        risk_score=0.2,
        probability_score=0.8,
        recommendation=Recommendation.ACCEPT,
        accepted=True,
        explanation="ok",
    )
    return RiskRequest(
        proposal=TradeProposal(
            strategy_id="test",
            symbol="EURUSD",
            direction="BUY",
            rationale="test",
            confidence_hint=0.5,
        ),
        timeframe=Timeframe.M5,
        entry_price=Decimal("1.2"),
        stop_loss=Decimal("1.19"),
        take_profit=Decimal("1.22"),
        ai_decision=decision,
        symbol=SymbolCapabilities(
            canonical_symbol="EURUSD",
            broker_symbol="EURUSD",
            asset_class=AssetClass.FOREX,
            tick_size=Decimal(".0001"),
            tick_value=Decimal("10"),
            digits=5,
            point=Decimal(".00001"),
            min_volume=Decimal(".01"),
            max_volume=Decimal("100"),
            volume_step=Decimal(".01"),
            trading_allowed=True,
        ),
        spread=Decimal(".0001"),
    )


def risk_account() -> AccountRiskSnapshot:
    return AccountRiskSnapshot(
        account_id="demo",
        balance=Decimal("10000"),
        equity=Decimal("10000"),
        free_margin=Decimal("9000"),
        used_margin=Decimal("0.10"),
        daily_risk_used_percent=Decimal("0"),
        weekly_loss_percent=Decimal("0"),
        monthly_loss_percent=Decimal("0"),
        peak_equity=Decimal("10000"),
        floating_drawdown_percent=Decimal("0"),
    )


def test_paper_runtime_terminal_outcomes_persist_refresh_and_notify(tmp_path: Path):
    async def run():
        db = SQLiteDatabase(tmp_path / "runtime.db")
        db.migrate()
        bus = EventBus()
        metrics = MetricsRegistry()
        sender = Sender()
        services = PaperTradingRuntimeComposer(
            bus,
            Broker(),
            KnowledgeBaseRepository(db),
            metrics,
        ).compose(
            storage_path=tmp_path / "performance.jsonl",
            notification_subscriber=NotificationSubscriber(sender, Formatter()),
        )
        now = datetime.now(UTC)
        outcomes = (
            "take_profit",
            "stop_loss",
            "breakeven",
            "trailing_stop",
            "manual_close",
            "partial_close",
        )
        for index, outcome in enumerate(outcomes):
            trade_id = f"trade-{index}"
            services.tracker.open(
                PaperTrade(
                    trade_id=trade_id,
                    symbol="XAUUSDC",
                    strategy_id="strategy-a",
                    opened_at=now,
                    entry=Decimal("100"),
                    volume=Decimal("0.10"),
                )
            )
            await services.tracker.terminal(
                trade_id,
                Decimal("101"),
                Decimal("1") if outcome != "stop_loss" else Decimal("-1"),
                Decimal("1"),
                outcome,
                now,
                "corr",
            )

        persisted = services.performance_storage.load_trade_outcomes()
        snapshot = services.performance_service.historical_snapshot()
        assert tuple(x.trade.outcome for x in persisted) == outcomes
        assert snapshot.performances[0].total_proposals == len(outcomes)
        assert services.adaptive.performance_service is services.performance_service
        assert metrics.snapshot()["paper_trade_closed"] == len(outcomes)
        assert metrics.snapshot()["strategy_performance_updates"] >= len(outcomes)
        assert any("paper.trade.closed:corr" == message for message in sender.messages)

    asyncio.run(run())


def test_paper_runtime_execution_uses_paper_policy_without_place_order(tmp_path: Path):
    async def run():
        db = SQLiteDatabase(tmp_path / "paper-execution.db")
        db.migrate()
        bus = EventBus()
        broker = Broker()
        repo = KnowledgeBaseRepository(db)
        services = PaperTradingRuntimeComposer(bus, broker, repo, MetricsRegistry()).compose(
            storage_path=tmp_path / "performance.jsonl"
        )
        market = MarketIntelligenceSnapshot(
            symbol="EURUSD",
            observed_at=datetime.now(UTC),
            asset_class="forex",
            market_available=True,
            session_open=True,
            continuous_market=False,
            health=MarketHealth.HEALTHY,
            activity=MarketActivity.ACTIVE,
        )
        normalized_request = risk_request().model_copy(
            update={
                "market": market,
            }
        )
        risk = await InstitutionalRiskEngine(bus, repo, MetricsRegistry()).evaluate(
            normalized_request, risk_account(), RiskPolicy()
        )
        result = await services.execution.execute(
            ExecutionRequest(
                request_id="paper-request",
                account_id="demo",
                proposal=normalized_request.proposal,
                ai_decision=normalized_request.ai_decision,
                risk_decision=risk,
                symbol=normalized_request.symbol,
                market=market,
                order_type=OrderType.BUY,
                requested_price=Decimal("1.2"),
                correlation_id="corr",
            )
        )
        assert result.status == "open"
        assert result.order_id == "paper-order-paper-request"
        assert broker.place_order_calls == 0

    asyncio.run(run())
