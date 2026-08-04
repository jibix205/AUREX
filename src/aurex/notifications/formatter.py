import html

from aurex.notifications.models import RuntimeNotification
from aurex.notifications.policy import NotificationPolicy


class NotificationFormatter:
    def __init__(self, policy=None):
        self.policy = policy or NotificationPolicy()

    def format(self, event):
        if event.event_type in {"execution.completed", "execution.failed"}:
            return RuntimeNotification(event_type=event.event_type, message=self._execution_message(event), severity=self.policy.classify(event.event_type).value)
        if event.event_type == "risk.rejected":
            return RuntimeNotification(event_type=event.event_type, message=self._risk_rejection_message(event), severity=self.policy.classify(event.event_type).value)
        labels = {
            "runtime.pipeline.started": "AUREX pipeline started",
            "runtime.pipeline.finished": "AUREX pipeline finished",
            "runtime.pipeline.failed": "AUREX pipeline failed",
            "runtime.pipeline.execution_complete": "AUREX pipeline execution step",
            "plugin.loaded": "Plugin loaded",
            "plugin.rejected": "Plugin rejected",
            "strategy.performance.updated": "Strategy performance updated",
            "paper.trade.closed": "Paper trade closed",
            "paper.trade.terminal": "Paper trade terminal",
        }
        title = labels.get(event.event_type, event.event_type)
        details = "\n".join(f"{key}: {value}" for key, value in event.payload.items() if value is not None)
        return RuntimeNotification(event_type=event.event_type, message=f"<b>{html.escape(title)}</b>\n{html.escape(details)}".strip(), severity=self.policy.classify(event.event_type).value)

    @staticmethod
    def _execution_message(event):
        payload = event.payload
        success = event.event_type == "execution.completed"
        title = "AUREX Trade Confirmation" if success else "AUREX Execution Incident"
        outcome = "Order accepted by broker" if success else "Order was not accepted"
        direction = str(payload.get("direction") or "").upper()
        symbol = str(payload.get("symbol") or "Unknown")
        strategy = str(payload.get("strategy") or "Unknown").replace("_", " ").title()
        lines = [
            f"<b>{title}</b>",
            html.escape(outcome),
            "",
            f"<b>{html.escape(symbol)} | {html.escape(direction or 'Direction unavailable')}</b>",
        ]
        volume = payload.get("volume")
        price = payload.get("price")
        if volume not in (None, "") or price not in (None, ""):
            summary = f"{volume or '?'} lot"
            if price not in (None, ""):
                summary += f" @ {price}"
            lines.append(html.escape(summary))
        stop_loss = payload.get("stop_loss")
        take_profit = payload.get("take_profit")
        if stop_loss not in (None, "") or take_profit not in (None, ""):
            lines.append(html.escape(f"SL {stop_loss or '-'} | TP {take_profit or '-'}"))
        lines.extend(("", f"<b>Strategy:</b> {html.escape(strategy)}"))
        for label, key in (("Order", "order_id"), ("Position", "position_id")):
            value = payload.get(key)
            if value not in (None, ""):
                lines.append(f"<b>{label}:</b> #{html.escape(str(value))}")
        if not success:
            reason = payload.get("broker_message") or payload.get("explanation")
            if reason not in (None, ""):
                lines.extend(("", f"<b>Reason:</b> {html.escape(str(reason))}"))
        return "\n".join(lines)

    @staticmethod
    def _risk_rejection_message(event):
        payload = event.payload
        reasons = payload.get("reasons") or []
        return "\n".join(
            (
                "<b>AUREX Risk Filter</b>",
                "Trade setup blocked",
                "",
                f"<b>{html.escape(str(payload.get('symbol') or 'Unknown'))} | "
                f"{html.escape(str(payload.get('strategy') or 'Unknown').replace('_', ' ').title())}</b>",
                f"<b>Reason:</b> {html.escape(_humanize_reasons(reasons))}",
            )
        )


def _humanize_reasons(reasons):
    if not reasons:
        return "Unknown"
    return ", ".join(str(reason).replace("_", " ").title() for reason in reasons)
