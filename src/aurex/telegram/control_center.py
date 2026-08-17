"""Interactive Telegram control-center routing through injected public services."""
from aurex.telegram.transport import TelegramTransportError
from aurex.telegram.ui import (
    account_mode_menu,
    alert_menu,
    analysis_menu,
    chart_menu,
    chart_timeframe_menu,
    main_menu,
    mode_acceptance_menu,
    mt5_menu,
    portfolio_menu,
    reports_menu,
    risk_menu,
    settings_menu,
    trading_menu,
)


class TelegramControlCenter:
    def __init__(
        self,
        transport,
        dashboards,
        controls,
        strategies=None,
        profile=None,
        symbols=None,
        risk=None,
        notifications=None,
        navigation=None,
        authorizer=None,
        conversations=None,
        wizard=None,
        account_modes=None,
        reports=None,
        dashboard=None,
        states=None,
        assistant=None,
    ):
        self.transport = transport
        self.dashboards = dashboards
        self.controls = controls
        self.strategies = strategies
        self.profile = profile
        self.symbols = symbols
        self.risk = risk
        self.notifications = notifications
        self.navigation = navigation
        self.authorizer = authorizer
        self.conversations = conversations
        self.wizard = wizard
        self.account_modes = account_modes
        self.reports = reports
        self.dashboard = dashboard
        self.states = states
        self.assistant = assistant

    async def handle(self, chat_id, callback_id, action, user=None, message_id=None):
        if self.authorizer and user and not self.authorizer.allowed(user, "/" + action.split(":")[0]):
            await self._answer(callback_id)
            await self._respond(chat_id, "Unauthorized.", main_menu(), message_id)
            return
        parts = action.split(":")
        root = parts[0]
        menu = main_menu()
        media = None
        page_name = root
        state = self.states.get(chat_id) if self.states else None
        if root == "menu" and len(parts) == 2:
            page_name = "reports_menu" if parts[1] == "reports" else parts[1]
            message = f"<b>AUREX | {parts[1].title()}</b>\n\nSelect a service."
            menus = {
                "trading": trading_menu,
                "portfolio": portfolio_menu,
                "analysis": analysis_menu,
                "reports": reports_menu,
                "settings": settings_menu,
            }
            menu = menus[parts[1]]()
            await self._answer(callback_id)
            await self._respond(chat_id, message, menu, message_id, page_name)
            return
        if root == "faq" and self.states:
            page_name = "settings"
            message = "<b>AUREX | Settings</b>\n\nSelect a service."
            await self._answer(callback_id)
            await self._respond(chat_id, message, settings_menu(), message_id, page_name)
            return
        if root == "back" and state:
            root = state.previous_page or "dashboard"
            page_name = root

        submenu = {
            "trading": trading_menu,
            "portfolio": portfolio_menu,
            "analysis": analysis_menu,
            "reports_menu": reports_menu,
            "settings": settings_menu,
        }
        if root in submenu:
            message = f"<b>AUREX | {root.replace('_menu', '').title()}</b>\n\nSelect a service."
            await self._answer(callback_id)
            await self._respond(chat_id, message, submenu[root](), message_id, root)
            return
        if root == "back" and self.navigation:
            root = self.navigation.back(str(getattr(user, "user_id", chat_id)))
        if root in {"home", "cancel"} and self.navigation:
            root = self.navigation.home(str(getattr(user, "user_id", chat_id)))

        if root == "refresh":
            target = parts[1] if len(parts) == 2 else (state.current_page if state else "dashboard")
            page = await self.dashboards.page(target)
            message = page.render()
        elif root == "mt5" and len(parts) >= 2 and parts[1] == "login" and self.conversations and user:
            self.conversations.begin_login(str(user.user_id))
            if state:
                state.conversation_state = "login_account"
                self.states.save(state)
            message = (
                "AUREX | MT5 Login\n\n"
                "Enter the MT5 account number.\n\n"
                "Send /cancel anytime to exit. Password messages are deleted after capture."
            )
            menu = mt5_menu()
        elif root == "risk" and len(parts) >= 3 and parts[1] == "edit" and self.conversations and user:
            self.conversations.begin_risk_edit(str(user.user_id), parts[2])
            if state:
                state.conversation_state = "risk_value"
                self.states.save(state)
            message = f"AUREX | Risk Editor\n\nEnter a new value for {parts[2]}.\nSend /cancel anytime."
            menu = risk_menu()
        elif root in {"positions", "orders", "confidence", "explain_trade"} and self.assistant:
            phrase = {"positions": "show open trades", "orders": "show pending orders", "confidence": "what is your confidence", "explain_trade": "why did you enter"}[root]
            response = await self.assistant.respond(chat_id, phrase, authorized_admin=True)
            message, menu = response.text, response.markup or main_menu()
            media = response.media
        elif root in {"help", "memory", "patterns", "replay"} and self.assistant:
            phrase = {
                "help": "help",
                "memory": "search memory",
                "patterns": "patterns",
                "replay": "replay last trade",
            }[root]
            response = await self.assistant.respond(chat_id, phrase, authorized_admin=True)
            message, menu = response.text, response.markup or main_menu()
            media = response.media
        elif root == "charts":
            page_name = "analysis"
            message = (
                "<b>AUREX | Charts</b>\n\n"
                "Request the latest stored chart or choose Gold or Bitcoin, then select a timeframe."
            )
            menu = chart_menu()
        elif root == "chartmenu" and len(parts) >= 2:
            page_name = "analysis"
            symbol_name = "Gold" if parts[1] == "XAUUSDC" else "Bitcoin"
            message = f"<b>AUREX | {symbol_name} Charts</b>\n\nChoose a timeframe."
            menu = chart_timeframe_menu(parts[1])
        elif root == "chart" and self.assistant:
            page_name = "analysis"
            if len(parts) >= 3:
                analysis = await self.assistant.respond(
                    chat_id, f"Analyze {parts[1]} {parts[2]}", authorized_admin=True
                )
                chart = await self.assistant.respond(chat_id, "show chart", authorized_admin=True)
                message = analysis.text if chart.media is not None else chart.text
                media = chart.media
            else:
                chart = await self.assistant.respond(chat_id, "show chart", authorized_admin=True)
                message, media = chart.text, chart.media
            menu = chart_timeframe_menu(parts[1]) if len(parts) >= 3 else chart_menu()
        elif root == "report" and self.assistant and len(parts) >= 2:
            response = await self.assistant.respond(chat_id, f"show {parts[1]} performance", authorized_admin=True)
            message, menu = response.text, response.markup or reports_menu()
        elif root in {"dashboard", "runtime", "strategies", "symbols", "trades", "reports", "news", "health", "errors", "recovery", "faq", "intelligence", "timeframes", "security"}:
            message = (await self.dashboards.page(root)).render()
        elif root == "account_mode":
            message = (await self.dashboards.page(root)).render()
            menu = account_mode_menu()
        elif root == "activity" and self.dashboard:
            message = self.dashboard.activity_card(chat_id)
        elif root == "notifications":
            message = (await self.dashboards.page(root)).render()
            menu = alert_menu()
        elif root == "notification_level" and state:
            message = self._alert_status(state)
            menu = alert_menu()
        elif root == "alerts" and state and len(parts) >= 2:
            option = parts[1]
            if option == "mute": state.silent = True
            elif option == "unmute": state.silent = False
            elif option == "trade": state.trade_alerts = not state.trade_alerts
            elif option == "system": state.system_alerts = not state.system_alerts
            elif option == "chart": state.chart_alerts = not state.chart_alerts
            elif option == "digest": state.daily_digest = not state.daily_digest
            elif option == "critical": state.critical_only = True
            elif option == "normal": state.critical_only = False
            self.states.save(state)
            message = self._alert_status(state)
            menu = alert_menu()
        elif root in {"assistant", "analyze", "confirm", "action"} and self.assistant:
            if root == "assistant": phrase = parts[1] if len(parts) > 1 else "dashboard"
            elif root == "analyze": phrase = f"Analyze {parts[1]} {parts[2]}"
            elif root == "confirm":
                action_name = parts[1] if len(parts) > 1 else ""
                phrase = {
                    "pause": "pause trading", "resume": "resume trading",
                    "restart": "restart scheduler", "logout": "log out of mt5",
                }.get(action_name, action_name.replace("_", " "))
            else: phrase = "confirm" if len(parts) > 1 and parts[1] == "confirm" else "cancel"
            response = await self.assistant.respond(chat_id, phrase, authorized_admin=True)
            message, menu = response.text, response.markup or main_menu()
            media = response.media
        elif root == "close_pos" and self.assistant and len(parts) >= 2:
            ticket = parts[1]
            response = await self.assistant.stage_close_ticket(chat_id, ticket, authorized_admin=True)
            message, menu = response.text, response.markup or main_menu()
            media = response.media
        elif root == "close_all_pos" and self.assistant:
            response = await self.assistant.respond(chat_id, "close all positions", authorized_admin=True)
            message, menu = response.text, response.markup or main_menu()
            media = response.media
        elif root == "mt5":
            message = (await self.dashboards.page(root)).render()
            menu = mt5_menu()
        elif root == "risk":
            message = (await self.dashboards.page(root)).render()
            menu = risk_menu()
        elif root in {"start", "pause", "resume", "restart", "stop"}:
            result = await getattr(self.controls, root)()
            message = result if isinstance(result, str) else f"Runtime {root} requested."
        elif root == "strategy" and self.strategies and len(parts) == 3:
            if parts[1] == "enable":
                self.strategies.enable(parts[2])
            elif parts[1] == "disable":
                self.strategies.disable(parts[2])
            elif parts[1] == "reload":
                self.strategies.reload(parts[2])
            else:
                message = "Unavailable strategy action."
            message = f"Strategy {parts[2]} {parts[1]} requested."
        elif root == "profile" and self.profile and len(parts) >= 2:
            action_name = parts[1]
            if action_name == "history":
                message = "Runtime Profile History\n" + ("\n".join(str(x) for x in self.profile.history()) or "No profile history.")
            elif action_name == "audit":
                message = "Runtime Profile Audit\n" + ("\n".join(str(x) for x in self.profile.audit()) or "No profile audit history.")
            elif action_name == "export":
                message = str(self.profile.export())
            elif action_name == "rollback" and len(parts) == 3:
                self.profile.rollback(parts[2])
                message = f"Runtime profile rolled back to {parts[2]}."
            else:
                message = "Unavailable profile action."
        elif root == "report" and self.reports and len(parts) >= 2:
            if parts[1] in {"csv", "pdf"}:
                message = await self.reports.deliver_report(chat_id, parts[1])
            else:
                message = "Unavailable report action."
        elif root == "mode" and self.account_modes and user and len(parts) >= 2:
            uid = str(getattr(user, "user_id", chat_id))
            if parts[1] in {"demo", "live"}:
                message = self.account_modes.warning(uid, parts[1])
                menu = mode_acceptance_menu(parts[1])
            elif parts[1] == "accept":
                profile = await self.account_modes.accept(uid)
                message = f"Runtime mode set to {profile.runtime_mode}."
            elif parts[1] == "cancel":
                self.account_modes.cancel(uid)
                message = "Runtime mode change cancelled."
            else:
                message = "Unavailable mode action."
        elif root == "logout":
            if self.wizard:
                self.wizard.logout()
            if self.conversations and user:
                self.conversations.cancel(str(user.user_id))
            if self.profile and hasattr(self.profile, "logout"):
                await self.profile.logout()
            message = "Operator session logged out and credentials removed."
        else:
            message = "<b>AUREX | Unavailable</b>\n\nThis control is not available in the current runtime."

        if media is not None:
            await self.transport.send_photo(
                chat_id, media, caption=message[:900], parse_mode="HTML"
            )
        await self._answer(callback_id)
        await self._respond(chat_id, message, menu, message_id, page_name)

    @staticmethod
    def _alert_status(state):
        enabled = lambda value: "On" if value else "Off"
        level = "Critical only" if state.critical_only else "Normal"
        return (
            "<b>AUREX | Alert Preferences</b>\n\n"
            f"<b>Muted:</b> {enabled(state.silent)}\n"
            f"<b>Trade alerts:</b> {enabled(state.trade_alerts)}\n"
            f"<b>System alerts:</b> {enabled(state.system_alerts)}\n"
            f"<b>Chart alerts:</b> {enabled(state.chart_alerts)}\n"
            f"<b>Daily digest:</b> {enabled(state.daily_digest)}\n"
            f"<b>Level:</b> {level}"
        )

    async def _answer(self, callback_id):
        try:
            await self.transport.answer_callback(callback_id)
        except TelegramTransportError as error:
            if "query is too old" not in str(error):
                raise

    async def _respond(self, chat_id, message, reply_markup, message_id=None, page="dashboard"):
        if self.dashboard is not None:
            if message_id is not None:
                state = self.dashboard.states.get(chat_id)
                state.dashboard_message_id = int(message_id)
                self.dashboard.states.save(state)
            await self.dashboard.show(chat_id, message, reply_markup, page=page)
            return
        if message_id is not None and hasattr(self.transport, "edit_message"):
            try:
                await self.transport.edit_message(chat_id, message_id, message, reply_markup)
            except TelegramTransportError as error:
                if "message is not modified" not in str(error):
                    raise
            return
        await self.transport.send_message(chat_id, message, reply_markup)
