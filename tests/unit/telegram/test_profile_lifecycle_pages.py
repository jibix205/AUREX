import asyncio

from aurex.telegram.control_center import TelegramControlCenter
from aurex.telegram.profile_lifecycle import TelegramProfileLifecycleService


class Dashboards:
    async def page(self, name):
        return type("Page", (), {"render": lambda self: name})()


class Transport:
    async def answer_callback(self, callback_id):
        self.answered = callback_id

    async def send_message(self, chat_id, message, menu=None):
        self.message = message


class Profile:
    def __init__(self):
        self.rolled = None

    def history(self):
        return (("v1", 1),)

    def audit(self):
        return ({"action": "save"},)

    def export(self):
        return {"runtime_mode": "paper"}

    def rollback(self, version):
        self.rolled = version


def test_control_center_profile_history_audit_export_and_rollback():
    async def run():
        transport = Transport()
        profile = Profile()
        center = TelegramControlCenter(transport, Dashboards(), None, profile=profile)
        await center.handle("chat", "cb", "profile:history")
        assert "v1" in transport.message
        await center.handle("chat", "cb", "profile:audit")
        assert "save" in transport.message
        await center.handle("chat", "cb", "profile:export")
        assert "runtime_mode" in transport.message
        await center.handle("chat", "cb", "profile:rollback:v1")
        assert profile.rolled == "v1"

    asyncio.run(run())


def test_telegram_profile_lifecycle_service_uses_public_profile_service():
    class Service:
        def preview(self, current, changes): return {**current, **changes}
        def update(self, current, changes): return {**current, **changes}
        def history(self): return ("h",)
        def rollback(self, version): return version
        def export_profile(self, current): return current
        def import_profile(self, payload): return payload
        def audit_history(self): return ("a",)

    facade = TelegramProfileLifecycleService(Service(), lambda: {"runtime_mode": "paper"})
    assert facade.preview({"runtime_mode": "demo"})["runtime_mode"] == "demo"
    assert facade.save({"runtime_mode": "demo"})["runtime_mode"] == "demo"
    assert facade.history() == ("h",)
    assert facade.rollback("v1") == "v1"
    assert facade.export()["runtime_mode"] == "paper"
    assert facade.import_profile({"runtime_mode": "paper"})["runtime_mode"] == "paper"
    assert facade.audit() == ("a",)
