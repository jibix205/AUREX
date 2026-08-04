import asyncio

from aurex.notifications import (
    DeliveryAction,
    NotificationConfiguration,
    NotificationPolicy,
    RuntimeNotification,
    TelegramNotificationSender,
)
from aurex.telegram.state import TelegramStateRepository


class Transport:
    def __init__(self): self.messages = []
    async def send_message(self, chat, message, parse_mode=None): self.messages.append((chat, message))


class Dashboard:
    def __init__(self): self.activity = []
    def record_activity(self, chat, **values): self.activity.append((chat, values))


def test_notification_matrix_and_filters(tmp_path):
    policy = NotificationPolicy()
    config = NotificationConfiguration(enabled=True, chat_ids=("1",))
    assert policy.classify("execution.failed").value == "critical"
    assert policy.classify("risk.rejected").value == "important"
    assert policy.classify("execution.completed").value == "informational"
    assert policy.decide(RuntimeNotification(event_type="runtime.pipeline.started", message="x"), config).action is DeliveryAction.LOG_ONLY

    state = TelegramStateRepository(tmp_path / "states.json").get("1")
    state.critical_only = True
    assert policy.decide(RuntimeNotification(event_type="risk.rejected", message="x"), config, state).action is DeliveryAction.LOG_ONLY
    assert policy.decide(RuntimeNotification(event_type="execution.failed", message="x"), config, state).action is DeliveryAction.PUSH
    state.critical_only = False
    state.trade_alerts = True
    assert policy.decide(RuntimeNotification(event_type="execution.completed", message="x"), config, state).action is DeliveryAction.PUSH
    state.trade_alerts = False
    state.daily_digest = True
    assert policy.decide(RuntimeNotification(event_type="report.daily.generated", message="x"), config, state).action is DeliveryAction.PUSH


def test_active_sender_suppresses_debug_and_informational_pushes_and_mute_is_real(tmp_path):
    async def run():
        transport, dashboard = Transport(), Dashboard()
        states = TelegramStateRepository(tmp_path / "states.json")
        config = NotificationConfiguration(enabled=True, chat_ids=("1",))
        sender = TelegramNotificationSender(transport, config, policy=NotificationPolicy(), states=states, dashboard=dashboard)
        await sender.send(RuntimeNotification(event_type="execution.completed", message="accepted"))
        await sender.send(RuntimeNotification(event_type="runtime.pipeline.started", message="debug"))
        assert transport.messages == []
        assert len(dash…9936 tokens truncated…=True,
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
