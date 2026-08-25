import asyncio

from aurex.core.events import DomainEvent
from aurex.notifications import *


class T:
 def __init__(self):self.messages=[]
 async def send_message(self,c,m):self.messages.append((c,m))
def test_disabled_and_enabled_notification_delivery():
 async def run():
  t=T();s=TelegramNotificationSender(t,NotificationConfiguration(enabled=True,chat_ids=('1',)));await NotificationSubscriber(s,NotificationFormatter()).handle(DomainEvent(event_id='e',event_type='runtime.pipeline.started',occurred_at=__import__('datetime').datetime.now(__import__('datetime').UTC),correlation_id='c'));assert t.messages
 asyncio.run(run())


def test_sender_accepts_startup_notification_without_event_type():
 async def run():
  t=T();s=TelegramNotificationSender(t,NotificationConfiguration(enabled=True,chat_ids=('1',)))
  await s.send(type('StartupNotification',(),{'message':'runtime ready'})())
  assert t.messages==[('1','runtime ready')]
 asyncio.run(run())
