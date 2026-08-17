"""Single callback registry and six-section Telegram navigation."""

from collections.abc import Iterable, Mapping


def _keyboard(rows: Iterable[Iterable[tuple[str, str]]]) -> Mapping[str, object]:
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": f"aurex:{action}"} for label, action in row]
            for row in rows
        ]
    }


def main_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Dashboard", "dashboard"), ("Trading", "menu:trading")),
            (("Portfolio", "menu:portfolio"), ("Analysis", "menu:analysis")),
            (("Reports", "menu:reports"), ("Settings", "menu:settings")),
            (("Guide", "help"),),
        )
    )


def portfolio_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Open Positions", "positions"), ("Pending Orders", "orders")),
            (("Today's Trades", "assistant:today trades"), ("Performance", "report:daily")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def trading_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Open Positions", "positions"), ("Orders", "orders")),
            (("Strategies", "strategies"), ("Markets", "symbols")),
            (("MT5 Account", "mt5"), ("Runtime", "runtime")),
            (("Pause", "confirm:pause"), ("Resume", "confirm:resume")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def analysis_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Intelligence", "intelligence"), ("Charts", "charts")),
            (("Bitcoin M15", "analyze:BTCUSDC:M15"), ("Ethereum M15", "analyze:ETHUSD:M15")),
            (("Patterns", "patterns"), ("Memory", "memory")),
            (("Replay", "replay"), ("Confidence", "confidence")),
            (("Explain Trade", "explain_trade"),),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def chart_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Latest Chart", "chart:latest"),),
            (("Gold", "chartmenu:XAUUSDC"), ("Bitcoin", "chartmenu:BTCUSDC")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def chart_timeframe_menu(symbol: str) -> Mapping[str, object]:
    return _keyboard(
        (
            (("M1", f"chart:{symbol}:M1"), ("M5", f"chart:{symbol}:M5")),
            (("M15", f"chart:{symbol}:M15"), ("M30", f"chart:{symbol}:M30")),
            (("H1", f"chart:{symbol}:H1"), ("H4", f"chart:{symbol}:H4")),
            (("D1", f"chart:{symbol}:D1"),),
            (("Back", "charts"), ("Home", "dashboard")),
        )
    )


def reports_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Today", "report:daily"), ("Weekly", "report:weekly")),
            (("Monthly", "report:monthly"), ("Performance", "reports")),
            (("Health", "health"), ("Errors", "errors")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def settings_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Account Mode", "account_mode"), ("Risk", "risk")),
            (("Symbols", "symbols"), ("Timeframes", "timeframes")),
            (("Alerts", "notifications"), ("Notification Level", "notification_level")),
            (("Security", "security"), ("Logout MT5", "confirm:logout")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def account_mode_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Demo Account", "mode:demo"), ("Live Account", "mode:live")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def confirmation_menu(action: str, second: bool = False) -> Mapping[str, object]:
    label = "Confirm Again" if second else "Confirm"
    return _keyboard((((label, f"action:confirm:{action}"), ("Cancel", "action:cancel")),))


def alert_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Mute", "alerts:mute"), ("Unmute", "alerts:unmute")),
            (("Trade Alerts", "alerts:trade"), ("System Alerts", "alerts:system")),
            (("Chart Alerts", "alerts:chart"), ("Daily Digest", "alerts:digest")),
            (("Critical Only", "alerts:critical"), ("Normal", "alerts:normal")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def mode_acceptance_menu(mode: str) -> Mapping[str, object]:
    label = "Live" if mode == "live" else "Demo"
    return _keyboard((((f"Accept {label}", "mode:accept"), ("Cancel", "mode:cancel")), (("Home", "dashboard"),)))


def mt5_menu() -> Mapping[str, object]:
    return _keyboard(((("Login / Change MT5", "mt5:login"), ("Refresh", "mt5")), (("Back", "back"), ("Home", "dashboard"))))


def risk_menu() -> Mapping[str, object]:
    return _keyboard(
        (
            (("Risk/Trade %", "risk:edit:risk_per_trade_percent"), ("Daily %", "risk:edit:max_daily_risk_percent")),
            (("Weekly %", "risk:edit:max_weekly_loss_percent"), ("Monthly %", "risk:edit:max_monthly_loss_percent")),
            (("Max Positions", "risk:edit:max_positions"), ("Refresh", "risk")),
            (("Back", "back"), ("Home", "dashboard")),
        )
    )


def assistant_menu(*actions: tuple[str, str]) -> Mapping[str, object]:
    rows = [list(actions[index : index + 2]) for index in range(0, len(actions), 2)]
    rows.append([("Control Center", "dashboard")])
    return _keyboard(rows)


def position_menu(positions: Iterable[Mapping[str, object]]) -> Mapping[str, object]:
    """Inline keyboard listing every actively trading position with a Close button."""
    rows = []
    for position in positions:
        ticket = position.get("ticket") or position.get("position_id")
        if not ticket:
            continue
        symbol = position.get("symbol") or "Unknown"
        rows.append(((f"Close {symbol} #{ticket}", f"close_pos:{ticket}"),))
    if rows:
        rows.append((("Close All Positions", "close_all_pos"),))
    rows.append((("Refresh", "positions"), ("Back", "back"), ("Home", "dashboard")))
    return _keyboard(rows)
