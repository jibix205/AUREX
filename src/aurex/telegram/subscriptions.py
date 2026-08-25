"""Compatibility event subscriber routed through the unified notification sender."""
from aurex.telegram.models import TelegramNotification


class EventNotificationSubscriber:
 """Deprecated compatibility shim; production uses notifications.NotificationSubscriber."""
 def __init__(self,notifications):self.notifications=notifications
 async def handle(self,event):
  messages={'runtime.started':'Runtime started','runtime.stopped':'Runtime stopped','risk.rejected':'Risk rejected','ai.decision_rejected':'AI rejected','trade.filled':'Trade opened','position.closed':'Trade closed','health.warning':'Health warning','recovery.completed':'Recovery completed','broker.disconnected':'Broker disconnected'}
  if event.event_type in messages:await self.notifications.send(TelegramNotification(message=messages[event.event_type],created_at=event.occurred_at,severity='critical' if event.event_type=='health.warning' else 'info'))
