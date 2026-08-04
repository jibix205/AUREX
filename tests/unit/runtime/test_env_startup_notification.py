import asyncio

from aurex.runtime.app import _send_startup_telegram
from aurex.runtime.env import EnvSecretProvider, env_list


def test_env_secret_provider_reads_values_without_printing(tmp_path):
    path = tmp_path / ".env"
    path.write_text("AUREX_TELEGRAM_TOKEN=abc\nAUREX_TELEGRAM_ADMIN_CHAT_IDS=1,2\n", encoding="utf-8")
    provider = EnvSecretProvider.from_file(path)
    assert provider.has_secret("AUREX_TELEGRAM_TOKEN")
    assert provider.retrieve("AUREX_TELEGRAM_TOKEN") == "abc"
    assert env_list(provider.retrieve("AUREX_TELEGRAM_ADMIN_CHAT_IDS")) == ("1", "2")


def test_startup_notification_skips_without_settings():
    async def run():
        class Logger:
            def info(self, *args): self.called = True

        logger = Logger()
        await _send_startup_telegram(EnvSecretProvider({}), "report", logger)
        assert logger.called

    asyncio.run(run())
