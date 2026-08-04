import asyncio

from aurex.telegram.dashboard_manager import PersistentDashboardManager
from aurex.telegram.state import ActivityEntry, TelegramStateRepository
from aurex.telegram.transport import TelegramTransportError


class Transport:
    def __init__(self):
        self.sent = []
        self.edited = []
        self.deleted_messages = []
        self.deleted = False

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None):
        self.sent.append((chat_id, text, reply_markup, parse_mode))
        return {"ok": True, "result": {"message_id": 100 + len(self.sent)}}

    async def edit_message(self, chat_id, message_id, text, reply_markup=None, parse_mode=None):
        if self.deleted:
            self.deleted = False
            raise TelegramTransportError("Bad Request: message to edit not found")
        self.edited.append((chat_id, message_id, text, reply_markup, parse_mode))
        return {"ok": True, "result": {"message_id": message_id}}

    async def delete_message(self, chat_id, message_id):
        self.deleted_messages.append((chat_id, message_id))


def test_dashboard_registry_persists_and_bounds_activity(tmp_path):
    path = tmp_path / "telegram.json"
    repository = TelegramStateRepository(path)
    state = repository.get("1")
    state.dashboard_message_id = 42
    state.selected_symbol = "XAUUSDC"
    for index in range(60):
        state.add_activity(ActivityEntry("trade", "important", f"item {index}", "detail"))
    repository.save(state)
    loaded = TelegramStateRepository(path).get("1")
    assert loaded.dashboard_message_id == 42
    assert loaded.selected_symbol == "XAUUSDC"
    assert len(loaded.activity) == 50


def test_repeated_start_reuses_dashboard_and_deleted_message_recovers(tmp_path):
    async def run():
        transport = Transport()
        repository = TelegramStateRepository(tmp_path / "telegram.json")
        manager = PersistentDashboardManager(transport, repository)
        await manager.show("1", "first")
        await manager.show("1", "second")
        assert len(transport.sent) == 1
        assert transport.edited[0][1] == 101
        transport.deleted = True
        await manager.show("1", "replacement")
        assert len(transport.sent) == 2
        assert repository.get("1").dashboard_message_id == 102

    asyncio.run(run())


def test_conversation_keeps_bounded_visible_answers_beside_user(tmp_path):
    async def run():
        transport = Transport()
        repository = TelegramStateRepository(tmp_path / "telegram.json")
        manager = PersistentDashboardManager(transport, repository)
        await manager.show("1", "dashboard")
        for index in range(22):
            await manager.reply("1", f"answer {index}")
        assert repository.get("1").dashboard_message_id == 101
        assert repository.get("1").conversation_message_id == 123
        assert len(repository.get("1").conversation_message_ids) == 20
        assert transport.deleted_messages == [("1", 102), ("1", 103)]

    asyncio.run(run())
