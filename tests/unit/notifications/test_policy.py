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
        assert len(dashboard.activity) == 1
        await sender.send(RuntimeNotification(event_type="execution.failed", message="failed"))
        assert transport.messages == [("1", "failed")]
        state = states.get("1"); state.silent = True; states.save(state)
        await sender.send(RuntimeNotification(event_type="broker.disconnected", message="offline"))
        assert len(transport.messages) == 1

    asyncio.run(run())
