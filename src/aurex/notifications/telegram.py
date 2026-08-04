import asyncio
from datetime import UTC, datetime, timedelta

from aurex.notifications.policy import DeliveryAction, NotificationPolicy


class TelegramNotificationSender:
 def __init__(self,transport,configuration,logger=None,dedupe_window=timedelta(minutes=10),policy=None,states=None,dashboard=None):
  self.transport,self.configuration,self.logger=transport,configuration,logger
  self.dedupe_window=dedupe_window
  self._last_delivery={}
  self.policy=policy
  self.states=states
  self.dashboard=dashboard
 async def send(self,notification):
  if not self.configuration.enabled:return
  for chat in self.configuration.chat_ids:
   event_type=getattr(notification,'event_type','runtime.started')
   state=self.states.get(str(chat)) if self.states is not None else None
   decision=(self.policy or NotificationPolicy()).decide(notification,self.configuration,state) if self.policy is not None else None
   if decision is not None and decision.action is DeliveryAction.LOG_ONLY:
    if self.logger:self.logger.debug('Telegram notification suppressed by policy: %s',event_type)
    continue
   if decision is not None and self.dashboard is not None:
    self.dashboard.record_activity(
     str(chat),category=decision.category,level=decision.level.value,
     title=_title(notification),detail=_plain(notification.message),reference=getattr(notification,'reference',None),
    )
    if decision.action is DeliveryAction.DASHBOARD:
     refresher=getattr(self.dashboard,'refresh_activity',None)
     if refresher is not None:await refresher(str(chat))
     continue
   key=(str(chat),event_type,notification.message)
   now=datetime.now(UTC)
   previous=self._last_delivery.get(key)
   if previous and now-previous<self.dedupe_window:
    continue
   for attempt in range(self.configuration.retries):
    try:
     try:
      await self.transport.send_message(chat,notification.message,parse_mode='HTML')
     except TypeError:
      await self.transport.send_message(chat,notification.message)
     self._last_delivery[key]=now
     if self.logger:self.logger.debug('Telegram notification delivered: %s',event_type)
     break
    except Exception as error:
     if self.logger:self.logger.warning('Telegram notification delivery failed: %s',error)
     if attempt+1<self.configuration.retries:await asyncio.sleep(2**attempt)


def _title(notification):
 message=_plain(getattr(notification,'message','AUREX notification'))
 return message.splitlines()[0][:80] if message else 'AUREX notification'


def _plain(value):
 import re
 return re.sub(r'<[^>]+>','',str(value)).strip()[:1000]
