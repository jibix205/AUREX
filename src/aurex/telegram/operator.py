"""Legacy compatibility interface; production uses runtime.telegram_operator."""
from datetime import UTC, datetime

from aurex.core.utilities.identifiers import new_correlation_id
from aurex.telegram.engine import TelegramControlEngine
from aurex.telegram.models import TelegramCommand, TelegramUser
from aurex.telegram.session import SessionManager
from aurex.telegram.transport import TelegramBotTransport
from aurex.telegram.ui import main_menu


class TelegramOperatorInterface:
    def __init__(self, transport: TelegramBotTransport, control: TelegramControlEngine, sessions: SessionManager, conversations=None): self.transport,self.control,self.sessions,self.conversations=transport,control,sessions,conversations
    async def show_menu(self, chat_id: str) -> None: await self.transport.send_message(chat_id, "AUREX Operator Control Center", main_menu())
    async def handle_update(self, update: dict) -> None:
        message=update.get("message")
        if message and self.conversations:
            user_id=str(message["from"]["id"]); reply=await self.conversations.text(user_id, str(message["chat"]["id"]), str(message["message_id"]), str(message.get("text", "")))
            await self.transport.send_message(str(message["chat"]["id"]), reply, main_menu());return
        callback=update.get("callback_query")
        if not callback:return
        user=callback["from"];chat_id=str(callback["message"]["chat"]["id"]);data=str(callback.get("data", ""))
        if not data.startswith("aurex:"):return
        action=data.split(":",1)[1];command=TelegramCommand(command=f"/{action}", user=TelegramUser(user_id=str(user["id"]),username=user.get("username")),received_at=datetime.now(UTC),correlation_id=new_correlation_id())
        result=await self.control.handle(command);await self.transport.answer_callback(str(callback["id"]));await self.transport.send_message(chat_id,result.response.message,main_menu())
