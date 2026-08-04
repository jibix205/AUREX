# TELEGRAM SETUP

Send `/start` to create or refresh the single persistent AUREX control-center message. Operators can
use its six sections or type questions such as `Analyze Gold H1`, `Show open trades`, and `Why was my
last order rejected?`. See [the assistant guide](docs/TELEGRAM_ASSISTANT.md) for intents,
notifications, preferences, and confirmation rules.

1. Create a Telegram bot with BotFather.
2. Store the bot token using SecretProvider/Windows DPAPI.
3. Configure authorized operator identities through the supported secret/configuration boundary.
4. Start `python -m aurex.runtime.app`.
5. Confirm Telegram transport starts only when the SecretProvider has a token.

Never place bot tokens or chat IDs in JSON, SQLite, logs, EventBus payloads, Telegram messages, source code, tests, or runtime profiles.
