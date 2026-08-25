"""Compatibility delivery facade; production uses notifications.TelegramNotificationSender."""
from aurex.telegram.models import TelegramNotification


class TelegramNotificationService:
    def __init__(self, transport, chat_ids: tuple[str,...]):self.transport,self.chat_ids=transport,chat_ids
    async def send(self, notification: TelegramNotification) -> None:
        for chat_id in self.chat_ids: await self.transport.send_message(chat_id, notification.message)
