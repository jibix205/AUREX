"""Runtime-owned Telegram operator polling loop."""
import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from aurex.aic.gemini import AurexGenerativeIntelligence, GeminiIntelligenceProvider
from aurex.runtime.env import EnvSecretProvider, env_list
from aurex.runtime.profile_service import RuntimeProfileService
from aurex.runtime.profile_store import RuntimeProfileStore
from aurex.secrets import WindowsDPAPISecretProvider
from aurex.telegram.account_mode import TelegramAccountModeService
from aurex.telegram.control_audit import ControlAuditRepository
from aurex.telegram.control_center import TelegramControlCenter
from aurex.telegram.conversation import ConversationController
from aurex.telegram.credentials import MT5LoginWizard
from aurex.telegram.dashboard_manager import PersistentDashboardManager
from aurex.telegram.dashboard_providers import CallableDashboardProvider
from aurex.telegram.guide import telegram_guide
from aurex.telegram.intelligence import (
    AurexConversationAssistant,
    AurexEntityExtractor,
    AurexIntentRouter,
    AurexServiceAdapter,
)
from aurex.telegram.models import TelegramUser
from aurex.telegram.pages import OperatorDashboardService
from aurex.telegram.profile_editor import TelegramProfileEditor
from aurex.telegram.risk_editor import TelegramRiskProfileEditor
from aurex.telegram.session import SessionManager
from aurex.telegram.state import TelegramStateRepository
from aurex.telegram.transport import TelegramBotTransport
from aurex.telegram.ui import main_menu


class _RuntimeControlProxy:
    def __init__(
        self,
        pause: Callable[[], Awaitable[None]],
        resume: Callable[[], Awaitable[None]],
        stop: Callable[[], None],
    ) -> None:
        self._pause = pause
        self._resume = resume
        self._stop = stop
        self.alerts_muted = False

    async def start(self) -> str:
        self.alerts_muted = False
        return "AUREX | Alerts\n\nTelegram alerts are active. Runtime remains online."

    async def pause(self) -> str:
        await self._pause()
        return "AUREX | Runtime\n\nScheduler paused. AUREX remains online."

    async def resume(self) -> str:
        await self._resume()
        return "AUREX | Runtime\n\nScheduler resumed."

    async def restart(self) -> str:
        await self.pause()
        await self.resume()
        return "AUREX | Runtime\n\nScheduler restarted. AUREX remains online."

    async def stop(self) -> str:
        self.alerts_muted = True
        return "AUREX | Alerts\n\nAlerts muted. Runtime is still running. Press Start Alerts to unmute."


class TelegramOperatorPoller:
    """Long-poll Telegram updates and route only public operator commands."""

    def __init__(
        self,
        transport: TelegramBotTransport,
        admin_chat_ids: tuple[str, ...],
        center: TelegramControlCenter,
        logger: logging.Logger,
        dashboard: PersistentDashboardManager | None = None,
        assistant: AurexConversationAssistant | None = None,
        startup_status: Callable[[], object] | None = None,
        uploads_root: Path | None = None,
    ) -> None:
        self._transport = transport
        self._admin_chat_ids = set(admin_chat_ids)
        self._center = center
        self._logger = logger
        self._dashboard = dashboard
        self._assistant = assistant
        self._startup_status = startup_status
        self._uploads_root = uploads_root or Path("data") / "telegram" / "uploads"
        self._offset: int | None = None

    async def run(self) -> None:
        self._logger.info("Telegram operator control center polling started.")
        while True:
            try:
                updates = await self._transport.updates(self._offset)
                for update in updates:
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        self._offset = update_id + 1
                    await self._handle_update(update)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                detail = str(error).lower()
                expected = ("timed out", "message is not modified", "query is too old")
                if any(marker in detail for marker in expected):
                    self._logger.debug("Telegram operator polling condition: %s", error)
                else:
                    self._logger.warning("Telegram operator polling failed: %s", error)
                await asyncio.sleep(1)

    async def _handle_update(self, update: Mapping[str, Any]) -> None:
        message = update.get("message")
        if isinstance(message, Mapping):
            await self._handle_message(message)
            return
        callback = update.get("callback_query")
        if isinstance(callback, Mapping):
            await self._handle_callback(callback)

    async def _handle_message(self, message: Mapping[str, Any]) -> None:
        chat = message.get("chat") if isinstance(message.get("chat"), Mapping) else {}
        user = message.get("from") if isinstance(message.get("from"), Mapping) else {}
        chat_id = str(chat.get("id", ""))
        if not self._authorized(chat_id):
            return
        user_id = str(user.get("id", chat_id))
        raw_text = str(message.get("text", "")).strip()
        text = raw_text.lower()
        document = message.get("document")
        if isinstance(document, Mapping) and self._assistant is not None:
            mime_type = str(document.get("mime_type", "")).lower()
            suffixes = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
            if mime_type in suffixes and document.get("file_id"):
                await self._handle_image(chat_id, message, document, suffixes[mime_type])
                return
        photos = message.get("photo")
        if isinstance(photos, list) and photos and self._assistant is not None:
            candidates = [item for item in photos if isinstance(item, Mapping) and item.get("file_id")]
            if candidates:
                selected = max(candidates, key=lambda item: int(item.get("file_size") or 0))
                await self._handle_image(chat_id, message, selected, ".jpg")
                return
        if text in {"/start", "start", "/menu", "menu"}:
            content = await self._startup_card()
            if self._dashboard:
                await self._dashboard.show(chat_id, content, main_menu(), page="dashboard")
                await self._dashboard.reply(
                    chat_id,
                    telegram_guide(),
                    main_menu(),
                )
            else:
                await self._transport.send_message(chat_id, content, main_menu())
            return
        tradingview_service = getattr(self._center, "tradingview_service", None)
        if tradingview_service is not None and text.startswith("/tv"):
            response = await tradingview_service.handle(raw_text)
            if self._dashboard:
                await self._dashboard.reply(chat_id, response, main_menu())
            else:
                await self._transport.send_message(chat_id, response, main_menu())
            return
        conversations = getattr(self._center, "conversations", None)
        if conversations is not None and conversations.active(user_id):
            reply = await conversations.text(user_id, chat_id, str(message.get("message_id", "")), str(message.get("text", "")))
            if self._dashboard:
                state = self._dashboard.states.get(chat_id)
                state.conversation_state = conversations.sessions.get(user_id).state.value
                self._dashboard.states.save(state)
            if self._dashboard:
                await self._dashboard.reply(
                    chat_id,
                    f"<b>AUREX | Secure Setup</b>\n\n{reply}",
                    main_menu(),
                )
            else:
                await self._transport.send_message(chat_id, reply, main_menu())
            return
        if self._assistant:
            response = await self._assistant.respond(chat_id, raw_text, authorized_admin=True)
            if self._dashboard:
                await self._dashboard.reply(chat_id, response.text, response.markup or main_menu())
            else:
                await self._transport.send_message(
                    chat_id, response.text, response.markup or main_menu(), parse_mode="HTML"
                )
            if response.media is not None:
                await self._transport.send_photo(
                    chat_id, response.media, caption=response.text[:900], parse_mode="HTML"
                )
            return
        await self._transport.send_message(chat_id, "Send /start to open AUREX.", main_menu())

    async def _handle_image(
        self,
        chat_id: str,
        message: Mapping[str, Any],
        attachment: Mapping[str, Any],
        suffix: str,
    ) -> None:
        path = self._uploads_root / f"{uuid.uuid4().hex}{suffix}"
        try:
            await self._transport.download_file(str(attachment["file_id"]), path)
            response = await self._assistant.respond_image(
                chat_id,
                path,
                str(message.get("caption", "")),
            )
            if self._dashboard:
                await self._dashboard.reply(chat_id, response.text, response.markup or main_menu())
            else:
                await self._transport.send_message(
                    chat_id, response.text, response.markup or main_menu(), parse_mode="HTML"
                )
        finally:
            path.unlink(missing_ok=True)

    async def _handle_callback(self, callback: Mapping[str, Any]) -> None:
        message = callback.get("message") if isinstance(callback.get("message"), Mapping) else {}
        chat = message.get("chat") if isinstance(message.get("chat"), Mapping) else {}
        source_user = callback.get("from") if isinstance(callback.get("from"), Mapping) else {}
        chat_id = str(chat.get("id", ""))
        message_id = message.get("message_id")
        callback_id = str(callback.get("id", ""))
        data = str(callback.get("data", ""))
        if not data.startswith("aurex:"):
            return
        if not self._authorized(chat_id):
            await self._transport.answer_callback(callback_id)
            self._logger.warning("Unauthorized Telegram administrative callback from chat %s", chat_id)
            for admin_chat in self._admin_chat_ids:
                if self._dashboard:
                    self._dashboard.record_activity(
                        admin_chat,
                        category="system",
                        level="critical",
                        title="Unauthorized administrative access",
                        detail=f"Blocked callback from chat {chat_id}.",
                    )
                await self._transport.send_message(
                    admin_chat,
                    "<b>AUREX Security Alert</b>\n\nUnauthorized administrative callback was blocked.",
                    parse_mode="HTML",
                )
            return
        user = TelegramUser(
            user_id=str(source_user.get("id", chat_id)),
            username=source_user.get("username"),
        )
        await self._center.handle(chat_id, callback_id, data.split(":", 1)[1], user, message_id)

    def _authorized(self, chat_id: str) -> bool:
        return chat_id in self._admin_chat_ids

    async def refresh_startup(self) -> None:
        if self._dashboard is None:
            return
        card = await self._startup_card()
        for chat_id in self._admin_chat_ids:
            await self._dashboard.refresh_startup(chat_id, card)

    async def _startup_card(self) -> str:
        value = self._startup_status() if self._startup_status else None
        if hasattr(value, "__await__"):
            value = await value
        if not isinstance(value, Mapping):
            return _welcome_message()
        lines = ["<b>AUREX | Control Center</b>", ""]
        lines.extend(f"<b>{key}:</b> {item}" for key, item in value.items())
        return "\n".join(lines)


def build_telegram_operator_poller(
    env: EnvSecretProvider,
    *,
    profile,
    profile_path: Path,
    broker,
    runtime_status: Callable[[], object],
    broker_status: Callable[[], Awaitable[object] | object],
    scheduler_status: Callable[[], object],
    strategies_status: Callable[[], object],
    symbols_status: Callable[[], object],
    risk_status: Callable[[], object],
    news_status: Callable[[], object],
    charts_status: Callable[[], object],
    trades_status: Callable[[], object],
    reports_status: Callable[[], object],
    notifications_status: Callable[[], object],
    readiness_validator=None,
    pause: Callable[[], Awaitable[None]],
    resume: Callable[[], Awaitable[None]],
    stop: Callable[[], None],
    logger: logging.Logger,
    aic_status: Callable[[], object] | None = None,
    memory_status: Callable[[], object] | None = None,
    pattern_status: Callable[[], object] | None = None,
    replay_status: Callable[[], object] | None = None,
    aic_runtime=None,
    states: TelegramStateRepository | None = None,
    dashboard: PersistentDashboardManager | None = None,
    root: Path | None = None,
    startup_status: Callable[[], object] | None = None,
    manual_order_prepare: Callable[[dict[str, str]], object] | None = None,
    manual_order_execute: Callable[[dict[str, str]], object] | None = None,
    crypto_analyzer=None,
    price_alert_create: Callable[[dict[str, str]], object] | None = None,
    plugin_registry=None,
    execution=None,
    tradingview_service=None,
) -> TelegramOperatorPoller | None:
    token_key = "AUREX_TELEGRAM_TOKEN"
    chat_ids = env_list(env.retrieve("AUREX_TELEGRAM_ADMIN_CHAT_IDS"))
    if not env.has_secret(token_key) or not chat_ids:
        logger.info("Telegram operator control center skipped; token or chat IDs unavailable.")
        return None
    providers = {
            "dashboard": CallableDashboardProvider(runtime_status),
            "runtime": CallableDashboardProvider(runtime_status),
            "mt5": CallableDashboardProvider(broker_status),
            "strategies": CallableDashboardProvider(strategies_status),
            "symbols": CallableDashboardProvider(symbols_status),
            "risk": CallableDashboardProvider(risk_status),
            "news": CallableDashboardProvider(news_status),
            "charts": CallableDashboardProvider(charts_status),
            "trades": CallableDashboardProvider(trades_status),
            "reports": CallableDashboardProvider(reports_status),
            "notifications": CallableDashboardProvider(notifications_status),
            "scheduler": CallableDashboardProvider(scheduler_status),
            "health": CallableDashboardProvider(lambda: {"Status": "Ready", "Checked": _clock()}),
            "recovery": CallableDashboardProvider(lambda: {"Status": "Standing by", "Action": "Use Restart if the scheduler is paused or unhealthy."}),
            "faq": CallableDashboardProvider(lambda: {"How To Use": "Send /start, then tap Dashboard, MT5, Runtime, Demo, Live, Pause, Resume, or Stop."}),
            "intelligence": CallableDashboardProvider(aic_status or (lambda: {"Status": "Unavailable"})),
            "memory": CallableDashboardProvider(memory_status or (lambda: {"Status": "Unavailable"})),
            "patterns": CallableDashboardProvider(pattern_status or (lambda: {"Status": "Unavailable"})),
            "replay": CallableDashboardProvider(replay_status or (lambda: {"Status": "Unavailable"})),
            "portfolio": CallableDashboardProvider(trades_status),
            "positions": CallableDashboardProvider(trades_status),
            "orders": CallableDashboardProvider(trades_status),
            "confidence": CallableDashboardProvider(aic_status or (lambda: {"Status": "Unavailable"})),
            "explain_trade": CallableDashboardProvider(memory_status or (lambda: {"Status": "Unavailable"})),
            "errors": CallableDashboardProvider(lambda: {"Status": "No unresolved critical error is exposed by the runtime."}),
            "timeframes": CallableDashboardProvider(symbols_status),
            "security": CallableDashboardProvider(lambda: {"Authorization": "Admin chat allowlist", "Secrets": "Windows DPAPI"}),
            "account_mode": CallableDashboardProvider(runtime_status),
            "notification_level": CallableDashboardProvider(notifications_status),
        }
    dashboards = OperatorDashboardService(providers)
    controls = _RuntimeControlProxy(pause=pause, resume=resume, stop=stop)
    profile_editor = TelegramProfileEditor(RuntimeProfileService(RuntimeProfileStore(profile_path)), profile)
    risk_editor = TelegramRiskProfileEditor(profile_editor)
    wizard = MT5LoginWizard(
        broker=broker,
        secrets=WindowsDPAPISecretProvider(profile_path.parents[1] / "data" / "secrets"),
    )
    sessions = SessionManager()
    transport = TelegramBotTransport(env, token_key)
    conversations = ConversationController(sessions, wizard, transport, risk_editor=risk_editor)
    root = root or profile_path.parents[1]
    states = states or TelegramStateRepository(root / "data" / "telegram" / "operator_state.json")
    dashboard = dashboard or PersistentDashboardManager(transport, states, logger)
    services = AurexServiceAdapter(
        providers={name: provider.callback for name, provider in providers.items()},
        broker=broker,
        profile_provider=lambda: profile_editor.current_profile,
        aic=aic_runtime,
        root=root,
        actions={
            "pause": lambda _: pause(),
            "resume": lambda _: resume(),
            "restart": lambda _: _restart_scheduler(pause, resume),
            "mute": lambda _: _set_alerts(states, chat_ids, True),
            "unmute": lambda _: _set_alerts(states, chat_ids, False),
            "trade_alerts": lambda _: _set_trade_alerts(states, chat_ids, True),
            "logout": lambda _: wizard.logout() or "MT5 credentials removed.",
            "close": lambda payload: _close_position(execution, profile_editor.current_profile.account_id, payload),
            "close_all": lambda payload: _close_all_positions(execution, profile_editor.current_profile.account_id, payload),
            "set_risk": lambda payload: _set_risk(risk_editor, payload),
            "prepare_strategy": lambda payload: _prepare_strategy(plugin_registry, payload),
            "enable_strategy": lambda payload: _set_strategy(plugin_registry, profile_editor, payload, True),
            "disable_strategy": lambda payload: _set_strategy(plugin_registry, profile_editor, payload, False),
            "prepare_manual_order": manual_order_prepare or (
                lambda _: {"prepared": False, "reason": "Manual order preparation is unavailable."}
            ),
            "manual_order": manual_order_execute or (
                lambda _: "Manual order execution is unavailable."
            ),
            "price_alert": price_alert_create or (
                lambda _: "Price alerts are unavailable."
            ),
        },
        crypto_analyzer=crypto_analyzer,
    )
    knowledge = getattr(getattr(aic_runtime, "learning", None), "knowledge", None)
    ai_layer = AurexGenerativeIntelligence(
        GeminiIntelligenceProvider(env.retrieve("GEMINI_API_KEY"), logger=logger),
        services=services,
        knowledge=knowledge,
        root=root,
        logger=logger,
    )
    assistant = AurexConversationAssistant(
        AurexIntentRouter(AurexEntityExtractor()), services, states, dashboard, ai_layer=ai_layer,
        audit=ControlAuditRepository(root / "data" / "telegram" / "control_audit.jsonl"),
    )
    center = TelegramControlCenter(
        transport,
        dashboards,
        controls,
        account_modes=TelegramAccountModeService(
            profile_editor,
            readiness_validator,
            acceptance_callback=lambda user_id, mode: _record_live_acceptance(
                states, user_id, mode, profile_editor.current_profile.account_id
            ),
        ),
        conversations=conversations,
        risk=risk_editor,
        wizard=wizard,
        dashboard=dashboard,
        states=states,
        assistant=assistant,
    )
    center.tradingview_service = tradingview_service
    return TelegramOperatorPoller(
        transport,
        chat_ids,
        center,
        logger,
        dashboard=dashboard,
        assistant=assistant,
        startup_status=startup_status or runtime_status,
        uploads_root=root / "data" / "telegram" / "uploads",
    )


def _welcome_message() -> str:
    return (
        "AUREX Operator Control Center\n\n"
        "Runtime connected. Select a panel below to inspect trading activity, MT5, risk, "
        "strategies, reports, and account mode."
    )


async def _restart_scheduler(pause, resume):
    await pause()
    await resume()
    return "Scheduler restarted."


def _set_alerts(states, chat_ids, muted):
    for chat_id in chat_ids:
        state = states.get(chat_id)
        state.silent = muted
        states.save(state)
    return "Alerts muted." if muted else "Alerts active."


def _set_trade_alerts(states, chat_ids, enabled):
    for chat_id in chat_ids:
        state = states.get(chat_id)
        state.trade_alerts = enabled
        states.save(state)
    return "Trade alerts enabled."


def _record_live_acceptance(states, user_id, mode, account_id):
    state = states.get(str(user_id))
    if mode == "live":
        state.context["live_execution_accepted_account"] = str(account_id)
    else:
        state.context.pop("live_execution_accepted_account", None)
    states.save(state)


async def _close_position(execution, account_id, payload):
    ticket = payload.get("ticket")
    if not ticket:
        return {"success": False, "title": "Close rejected", "message": "No position ticket was selected."}
    if execution is None:
        return {
            "success": False,
            "title": "Close unavailable",
            "message": "The execution safety gateway is unavailable. No position was closed.",
        }
    correlation_id = str(payload.get("idempotency_key") or f"telegram-close:{ticket}")
    result = await execution.close(
        str(account_id),
        str(ticket),
        correlation_id,
        mutation_id=correlation_id,
    )
    accepted = str(result.status) in {"closed", "partial"}
    broker_message = (
        result.broker_response.get("message")
        or result.broker_response.get("comment")
        or result.explanation
    )
    return {
        "success": accepted,
        "title": "Position close accepted" if accepted else "Position close rejected",
        "message": (
            f"Position #{ticket} close accepted by the execution gateway."
            if accepted
            else str(broker_message or "The execution gateway rejected the close request.")
        ),
    }


async def _close_all_positions(execution, account_id, payload):
    tickets = tuple(str(ticket) for ticket in payload.get("tickets", ()) if ticket)
    if not tickets:
        return {"success": False, "title": "Close rejected", "message": "No position tickets were selected."}
    if execution is None:
        return {
            "success": False,
            "title": "Close unavailable",
            "message": "The execution safety gateway is unavailable. No positions were closed.",
        }
    closed, failed = [], []
    correlation_id = str(payload.get("idempotency_key") or "telegram-close-all")
    for ticket in tickets:
        result = await execution.close(
            str(account_id),
            ticket,
            correlation_id,
            mutation_id=f"{correlation_id}:{ticket}",
        )
        if str(result.status) in {"closed", "partial"}:
            closed.append(ticket)
        else:
            broker_message = (
                result.broker_response.get("message")
                or result.broker_response.get("comment")
                or result.explanation
                or "rejected"
            )
            failed.append(f"#{ticket}: {broker_message}")
    if failed:
        return {
            "success": False,
            "title": "Close partially completed" if closed else "Close rejected",
            "message": f"Closed {len(closed)} of {len(tickets)} position(s).\n" + "\n".join(failed),
        }
    return {
        "success": True,
        "title": "All positions closed",
        "message": f"The execution gateway accepted close requests for all {len(closed)} position(s).",
    }


def _set_risk(risk_editor, payload):
    try:
        value = Decimal(str(payload.get("risk_percent")))
    except (ArithmeticError, ValueError):
        return {"success": False, "title": "Risk change rejected", "message": "The risk value is invalid."}
    if value < Decimal("0.01") or value > Decimal(5):
        return {"success": False, "title": "Risk change rejected", "message": "Risk must be between 0.01% and 5%."}
    profile = risk_editor.update({"risk_per_trade_percent": value})
    return {
        "success": True,
        "title": "Risk policy updated",
        "message": (
            f"Risk per trade is now {compact_decimal(profile.risk_policy.risk_per_trade_percent)}%. "
            "The active pipeline will use it on the next evaluation."
        ),
    }


def _prepare_strategy(plugin_registry, payload):
    if plugin_registry is None:
        return {"prepared": False, "reason": "The runtime strategy registry is unavailable."}
    requested = str(payload.get("strategy_id") or "").lower()
    matches = [
        item.manifest.plugin_id for item in plugin_registry.installed()
        if item.manifest.plugin_id.lower() == requested
    ]
    if len(matches) != 1:
        return {"prepared": False, "reason": f"Strategy '{requested or 'unknown'}' is not installed."}
    return {"prepared": True, "strategy_id": matches[0]}


def _set_strategy(plugin_registry, profile_editor, payload, enabled):
    prepared = _prepare_strategy(plugin_registry, payload)
    if not prepared.get("prepared"):
        return {"success": False, "title": "Strategy change rejected", "message": prepared["reason"]}
    strategy_id = prepared["strategy_id"]
    profile = profile_editor.current_profile
    if enabled:
        configured = tuple(dict.fromkeys((*profile.enabled_strategy_plugins, strategy_id)))
        disabled = tuple(item for item in profile.disabled_strategies if item != strategy_id)
        if profile.maximum_enabled_strategies and len(configured) > profile.maximum_enabled_strategies:
            return {"success": False, "title": "Strategy change rejected", "message": "Maximum enabled strategies would be exceeded."}
        plugin_registry.enable(strategy_id)
    else:
        configured = tuple(item for item in profile.enabled_strategy_plugins if item != strategy_id)
        disabled = tuple(dict.fromkeys((*profile.disabled_strategies, strategy_id)))
        plugin_registry.disable(strategy_id)
    profile_editor.update({"enabled_strategy_plugins": configured, "disabled_strategies": disabled})
    state = "enabled" if enabled else "disabled"
    return {
        "success": True,
        "title": f"Strategy {state}",
        "message": f"{strategy_id} is {state} for future strategy evaluations.",
    }

def _clock() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def compact_decimal(value: object) -> str:
    try:
        decimal = Decimal(str(value))
    except Exception:
        return str(value)
    return format(decimal.normalize(), "f")


def mask_reference(value: object) -> str:
    text = str(value)
    if len(text) <= 4:
        return "*" * len(text)
    return text[:2] + "*" * (len(text) - 4) + text[-2:]
