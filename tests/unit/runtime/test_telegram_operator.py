import asyncio
from types import SimpleNamespace

from aurex.runtime.telegram_operator import TelegramOperatorPoller


class Transport:
    def __init__(self):
        self.messages = []
        self.answered = []

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None):
        self.messages.append((chat_id, text, reply_markup))

    async def answer_callback(self, callback_id):
        self.answered.append(callback_id)

    async def download_file(self, file_id, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"image")
        return destination


class Center:
    def __init__(self):
        self.calls = []

    async def handle(self, chat_id, callback_id, action, user, message_id=None):
        self.calls.append((chat_id, callback_id, action, user.user_id, message_id))


class Logger:
    def info(self, *args):
        pass

    def warning(self, *args):
        pass


def test_telegram_poller_start_and_callback_are_admin_scoped():
    async def run():
        transport = Transport()
        center = Center()
        poller = TelegramOperatorPoller(transport, ("123",), center, Logger())
        await poller._handle_update({"message": {"chat": {"id": 123}, "from": {"id": 123}, "text": "/start"}})
        assert "AUREX Operator Control Center" in transport.messages[0][1]
        assert transport.messages[0][2]["inline_keyboard"]
        await poller._handle_update(
            {
                "callback_query": {
                    "id": "cb",
                    "from": {"id": 123},
                    "message": {"chat": {"id": 123}, "message_id": 77},
                    "data": "aurex:dashboard",
                }
            }
        )
        assert center.calls == [("123", "cb", "dashboard", "123", 77)]

    asyncio.run(run())


def test_telegram_poller_routes_uploaded_chart_to_assistant_and_cleans_file(tmp_path):
    class Assistant:
        def __init__(self):
            self.calls = []

        async def respond_image(self, chat_id, path, caption):
            self.calls.append((chat_id, path.suffix, path.read_bytes(), caption))
            return SimpleNamespace(text="<b>Chart analyzed</b>", markup=None)

    async def run():
        transport = Transport()
        assistant = Assistant()
        poller = TelegramOperatorPoller(
            transport, ("123",), Center(), Logger(), assistant=assistant,
            uploads_root=tmp_path,
        )
        await poller._handle_update({"message": {
            "chat": {"id": 123}, "from": {"id": 123}, "caption": "Analyze Gold M15",
            "document": {"file_id": "chart", "mime_type": "image/png", "file_size": 100},
        }})
        assert assistant.calls == [("123", ".png", b"image", "Analyze Gold M15")]
        assert "Chart analyzed" in transport.messages[0][1]
        assert list(tmp_path.iterdir()) == []

    asyncio.run(run())
