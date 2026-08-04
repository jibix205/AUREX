import asyncio
from pathlib import Path
from types import SimpleNamespace

from aurex.telegram.control_center import TelegramControlCenter
from aurex.telegram.state import TelegramStateRepository
from aurex.telegram.ui import (
    account_mode_menu,
    alert_menu,
    analysis_menu,
    chart_menu,
    chart_timeframe_menu,
    confirmation_menu,
    main_menu,
    mt5_menu,
    portfolio_menu,
    reports_menu,
    risk_menu,
    settings_menu,
    trading_menu,
)


def _actions(markup):
    return [
        button["callback_data"].removeprefix("aurex:")
        for row in markup["inline_keyboard"]
        for button in row
    ]


class Transport:
    def __init__(self):
        self.photos = []

    async def answer_callback(self, callback_id):
        return None

    async def send_photo(self, chat_id, path, caption="", parse_mode=None):
        self.photos.append((chat_id, path, caption, parse_mode))


class Dashboards:
    async def page(self, name):
        return SimpleNamespace(render=lambda: f"<b>AUREX | {name.title()}</b>\n\nReady")


class Dashboard:
    def __init__(self, states):
        self.states = states
        self.messages = []

    async def show(self, chat_id, message, markup, page="dashboard"):
        self.messages.append((chat_id, message, markup, page))

    def activity_card(self, chat_id):
        return "<b>AUREX | Activity</b>"


class Assistant:
    def __init__(self, image):
        self.image = image

    async def respond(self, chat_id, phrase, authorized_admin=False):
        media = self.image if phrase == "show chart" else None
        return SimpleNamespace(text=f"<b>AUREX</b>\n\n{phrase}", markup=main_menu(), media=media)


class Conversations:
    def begin_login(self, user_id):
        return None

    def begin_risk_edit(self, user_id, field):
        return None


class AccountModes:
    def warning(self, user_id, mode):
        return f"Confirm {mode}."

    async def accept(self, user_id):
        return SimpleNamespace(runtime_mode="demo")

    def cancel(self, user_id):
        return None


def test_every_visible_callback_has_a_concrete_route(tmp_path):
    async def run():
        image = tmp_path / "chart.png"
        image.write_bytes(b"png")
        states = TelegramStateRepository(tmp_path / "states.json")
        dashboard = Dashboard(states)
        transport = Transport()
        center = TelegramControlCenter(
            transport,
            Dashboards(),
            SimpleNamespace(),
            conversations=Conversations(),
            account_modes=AccountModes(),
            dashboard=dashboard,
            states=states,
            assistant=Assistant(image),
        )
        user = SimpleNamespace(user_id="operator")
        menus = (
            main_menu(), trading_menu(), portfolio_menu(), analysis_menu(), reports_menu(),
            settings_menu(), account_mode_menu(), alert_menu(), mt5_menu(), risk_menu(),
            chart_menu(), chart_timeframe_menu("XAUUSDC"), chart_timeframe_menu("BTCUSDC"),
            confirmation_menu("pause"),
        )
        actions = sorted(set(action for menu in menus for action in _actions(menu)))
        for index, action in enumerate(actions, start=1):
            await center.handle("1", f"callback-{index}", action, user, str(100 + index))
            assert dashboard.messages, action
            assert "not available in the current runtime" not in dashboard.messages[-1][1].lower(), action

        chart_actions = [action for action in actions if action.startswith("chart:")]
        assert len(transport.photos) == len(chart_actions)
        assert {Path(item[1]).name for item in transport.photos} == {"chart.png"}

    asyncio.run(run())


def test_all_callback_payloads_fit_telegram_limit():
    menus = (
        main_menu(), trading_menu(), portfolio_menu(), analysis_menu(), reports_menu(),
        settings_menu(), account_mode_menu(), alert_menu(), mt5_menu(), risk_menu(),
        chart_menu(), chart_timeframe_menu("XAUUSDC"), chart_timeframe_menu("BTCUSDC"),
        confirmation_menu("manual_order", second=True),
    )
    callbacks = [
        button["callback_data"]
        for menu in menus
        for row in menu["inline_keyboard"]
        for button in row
    ]
    assert callbacks
    assert all(len(callback.encode("utf-8")) <= 64 for callback in callbacks)
