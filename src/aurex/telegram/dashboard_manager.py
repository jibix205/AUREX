"""Persistent control-center message coordinator."""

from __future__ import annotations

import html
from collections.abc import Mapping

from aurex.telegram.state import ActivityEntry, TelegramStateRepository
from aurex.telegram.transport import TelegramTransportError
from aurex.telegram.ui import main_menu


class PersistentDashboardManager:
    def __init__(self, transport, states: TelegramStateRepository, logger=None) -> None:
        self.transport = transport
        self.states = states
        self.logger = logger

    async def show(
        self,
        chat_id: str,
        text: str,
        reply_markup: Mapping[str, object] | None = None,
        *,
        page: str = "dashboard",
    ) -> int:
        state = self.states.get(chat_id)
        state.navigate(page)
        if page == "dashboard":
            state.context["dashboard_card"] = text[:3500]
        markup = reply_markup or main_menu()
        if state.dashboard_message_id is not None:
            try:
                await self.transport.edit_message(
                    chat_id,
                    state.dashboard_message_id,
                    text,
                    markup,
                    parse_mode="HTML",
                )
                self.states.save(state)
                return state.dashboard_message_id
            except TelegramTransportError as error:
                detail = str(error).lower()
                if "message is not modified" in detail:
                    self.states.save(state)
                    return state.dashboard_message_id
                if not self._replaceable(detail):
                    raise
                if self.logger:
                    self.logger.info("Replacing inaccessible Telegram dashboard for chat %s", chat_id)
        response = await self.transport.send_message(chat_id, text, markup, parse_mode="HTML")
        message_id = self._message_id(response)
        if message_id is None:
            raise TelegramTransportError("Telegram did not return a dashboard message ID.")
        state.dashboard_message_id = message_id
        self.states.save(state)
        return message_id

    async def refresh_startup(self, chat_id: str, text: str) -> None:
        await self.show(chat_id, text, main_menu(), page="dashboard")

    async def reply(
        self,
        chat_id: str,
        text: str,
        reply_markup: Mapping[str, object] | None = None,
    ) -> int:
        """Post a requested answer and keep a bounded visible conversation history."""
        state = self.states.get(chat_id)
        response = await self.transport.send_message(
            chat_id,
            text,
            reply_markup or main_menu(),
            parse_mode="HTML",
        )
        message_id = self._message_id(response)
        if message_id is None:
            raise TelegramTransportError("Telegram did not return a conversation message ID.")
        state.conversation_message_id = message_id
        state.conversation_message_ids.append(message_id)
        while len(state.conversation_message_ids) > 20:
            expired = state.conversation_message_ids.pop(0)
            if expired == state.dashboard_message_id:
                continue
            try:
                await self.transport.delete_message(chat_id, expired)
            except TelegramTransportError:
                pass
        state.touch()
        self.states.save(state)
        return message_id

    def record_activity(
        self,
        chat_id: str,
        *,
        category: str,
        level: str,
        title: str,
        detail: str,
        reference: str | None = None,
    ) -> None:
        state = self.states.get(chat_id)
        state.add_activity(ActivityEntry(category, level, title, detail, reference=reference))
        self.states.save(state)

    def activity_card(self, chat_id: str, category: str | None = None, page: int = 0) -> str:
        entries = self.states.get(chat_id).activity
        if category:
            entries = [entry for entry in entries if entry.category == category]
        selected = entries[max(0, page) * 6 : max(0, page) * 6 + 6]
        lines = ["<b>AUREX | Recent Activity</b>", ""]
        for entry in selected:
            lines.append(
                f"<b>{html.escape(entry.title)}</b>\n"
                f"{html.escape(entry.detail)}\n"
                f"<i>{html.escape(entry.occurred_at[:19].replace('T', ' '))} UTC</i>"
            )
        if not selected:
            lines.append("Information is not currently available.")
        return "\n\n".join(lines)

    async def refresh_activity(self, chat_id: str) -> None:
        state = self.states.get(chat_id)
        if state.current_page != "dashboard" or state.dashboard_message_id is None:
            return
        base = state.context.get("dashboard_card")
        if not base or not state.activity:
            return
        latest = state.activity[0]
        text = (
            f"{base}\n\n<b>Latest activity</b>\n"
            f"{html.escape(latest.title)}: {html.escape(latest.detail[:240])}"
        )
        try:
            await self.transport.edit_message(
                chat_id,
                state.dashboard_message_id,
                text,
                main_menu(),
                parse_mode="HTML",
            )
        except TelegramTransportError as error:
            detail = str(error).lower()
            if "message is not modified" in detail:
                return
            if self._replaceable(detail):
                await self.show(chat_id, text, main_menu(), page="dashboard")
                return
            raise

    @staticmethod
    def _message_id(response) -> int | None:
        result = response.get("result", {}) if isinstance(response, Mapping) else {}
        value = result.get("message_id") if isinstance(result, Mapping) else None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _replaceable(message: str) -> bool:
        return any(
            marker in message
            for marker in (
                "message to edit not found",
                "message can't be edited",
                "message_id_invalid",
                "chat not found",
            )
        )
