"""One deterministic notification classification and delivery policy."""

from dataclasses import dataclass
from enum import StrEnum


class NotificationLevel(StrEnum):
    CRITICAL = "critical"
    IMPORTANT = "important"
    INFORMATIONAL = "informational"
    DEBUG = "debug"


class DeliveryAction(StrEnum):
    PUSH = "push"
    DASHBOARD = "dashboard"
    LOG_ONLY = "log_only"


CRITICAL_EVENTS = {
    "broker.disconnected",
    "broker.reconnection_failed",
    "runtime.pipeline.failed",
    "execution.failed",
    "risk.kill_switch_activated",
    "risk.drawdown_limit_triggered",
    "telegram.authorization_failed",
    "database.persistence_failed",
    "scheduler.repeated_failure",
}
IMPORTANT_EVENTS = {
    "trade.opened",
    "trade.closed",
    "position.closed",
    "risk.rejected",
    "broker.rejected",
    "account.mode.changed",
    "mt5.login.result",
    "strategy.enabled",
    "strategy.disabled",
    "risk.setting.changed",
}
DEBUG_EVENTS = {
    "runtime.pipeline.started",
    "runtime.pipeline.finished",
    "runtime.pipeline.coordinator_complete",
    "runtime.pipeline.news_complete",
    "runtime.pipeline.adaptive_complete",
    "runtime.pipeline.ai_complete",
    "runtime.pipeline.risk_complete",
    "runtime.pipeline.execution_complete",
    "paper.trade.terminal",
    "paper.trade.closed",
    "telegram.poll.timeout",
    "telegram.query.expired",
    "telegram.message.not_modified",
}


@dataclass(frozen=True)
class NotificationDecision:
    level: NotificationLevel
    action: DeliveryAction
    category: str


class NotificationPolicy:
    def classify(self, event_type: str) -> NotificationLevel:
        if event_type in CRITICAL_EVENTS:
            return NotificationLevel.CRITICAL
        if event_type in IMPORTANT_EVENTS:
            return NotificationLevel.IMPORTANT
        if event_type in DEBUG_EVENTS or event_type.startswith("plugin.registration"):
            return NotificationLevel.DEBUG
        return NotificationLevel.INFORMATIONAL

    def decide(self, notification, configuration, chat_state=None) -> NotificationDecision:
        event_type = str(getattr(notification, "event_type", "runtime.informational"))
        level = self.classify(event_type)
        category = self._category(event_type)
        if level is NotificationLevel.DEBUG:
            return NotificationDecision(level, DeliveryAction.LOG_ONLY, category)
        if not getattr(configuration, "enabled", False):
            return NotificationDecision(level, DeliveryAction.LOG_ONLY, category)
        categories = tuple(getattr(configuration, "categories", ()) or ())
        if categories and category not in categories and event_type not in categories:
            return NotificationDecision(level, DeliveryAction.LOG_ONLY, category)
        silent = bool(getattr(configuration, "silent", False))
        critical_only = bool(getattr(configuration, "critical_only", False))
        if chat_state is not None:
            silent = silent or chat_state.silent
            critical_only = critical_only or chat_state.critical_only
        if silent or (critical_only and level is not NotificationLevel.CRITICAL):
            return NotificationDecision(level, DeliveryAction.LOG_ONLY, category)
        if level is NotificationLevel.CRITICAL:
            if chat_state is not None and not chat_state.system_alerts:
                return NotificationDecision(level, DeliveryAction.DASHBOARD, category)
            return NotificationDecision(level, DeliveryAction.PUSH, category)
        trade_opt_in = bool(getattr(configuration, "trade_alerts", False))
        daily_opt_in = bool(getattr(configuration, "daily_digest", False))
        if level is NotificationLevel.IMPORTANT and chat_state is not None:
            trade_opt_in = trade_opt_in or chat_state.trade_alerts
            if trade_opt_in and category == "trade":
                return NotificationDecision(level, DeliveryAction.PUSH, category)
        if event_type == "execution.completed" and chat_state is not None:
            if (trade_opt_in or chat_state.trade_alerts) and category == "trade":
                return NotificationDecision(level, DeliveryAction.PUSH, category)
        if event_type == "report.daily.generated":
            daily_opt_in = daily_opt_in or bool(chat_state and chat_state.daily_digest)
            if daily_opt_in:
                return NotificationDecision(level, DeliveryAction.PUSH, category)
        return NotificationDecision(level, DeliveryAction.DASHBOARD, category)

    @staticmethod
    def _category(event_type: str) -> str:
        prefix = event_type.split(".", 1)[0]
        if prefix in {"execution", "trade", "position", "risk", "broker"}:
            return "trade" if prefix in {"execution", "trade", "position"} else prefix
        if prefix in {"runtime", "scheduler", "database", "telegram", "health"}:
            return "system"
        if prefix in {"chart", "aic"}:
            return "chart"
        if prefix == "report":
            return "report"
        return prefix
