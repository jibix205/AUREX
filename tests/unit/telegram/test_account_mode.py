import asyncio
from types import SimpleNamespace

import pytest

from aurex.telegram.account_mode import NFA_RISK_WARNING, TelegramAccountModeService


class Editor:
    def __init__(self):
        self.value = SimpleNamespace(runtime_mode="demo")

    def update(self, changes):
        self.value = SimpleNamespace(**{**self.value.__dict__, **changes})
        return self.value


class Readiness:
    def __init__(self, allowed):
        self.allowed = allowed

    async def validate(self):
        return SimpleNamespace(pipeline_allowed=self.allowed)


def test_account_mode_requires_warning_acceptance_for_demo_and_live():
    async def run():
        editor = Editor()
        service = TelegramAccountModeService(editor, Readiness(True))
        warning = service.warning("u", "live")
        assert "not financial advice" in warning
        assert NFA_RISK_WARNING in warning
        profile = await service.accept("u")
        assert profile.runtime_mode == "live"

        service.warning("u", "demo")
        profile = await service.accept("u")
        assert profile.runtime_mode == "demo"

    asyncio.run(run())


def test_live_mode_rejects_when_readiness_fails():
    async def run():
        service = TelegramAccountModeService(Editor(), Readiness(False))
        service.warning("u", "live")
        with pytest.raises(RuntimeError):
            await service.accept("u")

    asyncio.run(run())


def test_account_preferences_are_staged_until_warning_is_accepted():
    async def run():
        service = TelegramAccountModeService(Editor(), Readiness(True))
        service.edit_account_preferences("u", "demo", "CURRENT_MT5_ACCOUNT", "CURRENT_MT5_BROKER", "CURRENT_MT5_SERVER")
        profile = await service.accept("u")
        assert profile.account_id == "CURRENT_MT5_ACCOUNT"
        assert profile.broker == "CURRENT_MT5_BROKER"
        assert profile.server == "CURRENT_MT5_SERVER"

    asyncio.run(run())
