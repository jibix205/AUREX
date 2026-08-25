"""Launch AUREX with: python -m aurex.runtime.app."""
import asyncio
import json
import logging
import signal
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from aurex.ai_adaptive import AdaptiveConfiguration, AdaptiveEngine, AdaptiveHistory
from aurex.aic.crypto import CryptoAnalyzer
from aurex.aic.runtime import build_aic_runtime
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.logging import configure_logging
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution import (
    DemoExecutionAdapter,
    ExecutionRequest,
    LiveExecutionAdapter,
    OrderType,
    PaperExecutionAdapter,
    RuntimeModeExecutionPolicy,
)
from aurex.infrastructure.broker import OfficialMT5Gateway
from aurex.infrastructure.broker.mt5_market_data_adapter import MT5MarketDataAdapter
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.news_filter import NewsFilter, NewsFilterConfiguration
from aurex.notifications import (
    NotificationConfiguration,
    NotificationFormatter,
    NotificationPolicy,
    NotificationSubscriber,
    TelegramNotificationSender,
)
from aurex.observability import ReadOnlyLatencyProfiler
from aurex.plugins import PluginCompatibilityChecker, PluginLoader, PluginRegistry
from aurex.recovery import ReconciliationService, RecoveryReconciler
from aurex.research import ResearchDatasetRepository, ResearchDatasetService, ResearchSyncRequest, TradingViewApiConnector
from aurex.risk import RiskRequest
from aurex.runtime.account_snapshot_provider import AccountRiskReadiness
from aurex.runtime.bootstrap import RuntimeBootstrap, RuntimeDependencies
from aurex.runtime.env import EnvSecretProvider, env_list
from aurex.runtime.handlers import StructureUpdateHandler
from aurex.runtime.lifecycle import RuntimeLifecycle
from aurex.runtime.plugins import PluginDiscoveryService, RuntimeStrategyConfiguration
from aurex.runtime.profile import load_runtime_profile
from aurex.runtime.readiness import RuntimeReadinessValidator
from aurex.runtime.symbol_readiness import probe_configured_symbols, ready_mapping
from aurex.runtime.scheduler import AsyncRuntimeScheduler
from aurex.runtime.telegram_operator import (
    build_telegram_operator_poller,
    compact_decimal,
    mask_reference,
)
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
from aurex.scheduler import SchedulerJob, SchedulerPriority
from aurex.strategy_coordinator import StrategyCoordinator
from aurex.strategy_data import StrategyMarketDataProvider
from aurex.strategy_data.indicators import IndicatorCalculator
from aurex.strategy_data.session.provider import SessionCalendar, StrategySessionProvider
from aurex.strategy_performance import StrategyLossCircuitBreaker
from aurex.telegram.dashboard_manager import PersistentDashboardManager
from aurex.telegram.price_alerts import TelegramPriceAlertService
from aurex.telegram.state import TelegramStateRepository
from aurex.telegram.transport import TelegramBotTransport
from aurex.telegram.tradingview import TradingViewTelegramService


async def run() -> None:
    """Build, start, and keep the dependency-injected AUREX runtime alive."""
    root = Path(__file__).resolve().parents[3]
    logger = configure_logging(log_directory=root / "logs" / "application")
    env = EnvSecretProvider.from_file(root / ".env")
    telegram_states = TelegramStateRepository(root / "data" / "telegram" / "operator_state.json")
    telegram_dashboard = PersistentDashboardManager(
        TelegramBotTransport(env, "AUREX_TELEGRAM_TOKEN"), telegram_states, logger
    )
    terminal_path = env.retrieve("AUREX_MT5_TERMINAL_PATH")
    dependencies = RuntimeDependencies(
        gateway_factory=lambda: OfficialMT5Gateway(terminal_path=terminal_path)
    )
    container = RuntimeBootstrap(root, dependencies).build()
    lifecycle = RuntimeLifecycle(container, AsyncRuntimeScheduler(container.scheduler))
    telegram_task: asyncio.Task | None = None
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass
    try:
        # Broker connection/discovery happens before readiness and scheduler registration.
        await lifecycle.startup(start_scheduler=False)
        plugin_registry = None
        market_adapter = None
        strategy_guard = None
        try:
            profile = load_runtime_profile(root / "config" / "runtime_profile.json")
            profile = _profile_with_env_notifications(profile, env)
            _register_runtime_notifications(
                container,
                profile.notification_configuration,
                env,
                logger,
                telegram_states,
                telegram_dashboard,
            )
            plugin_registry = await _load_strategy_plugins(profile, container)
            market_adapter = await _seed_market_state(profile, container)
            await _run_read_only_preflight(profile, container, logger)
            if container.kill_switch is not None:
                container.kill_switch.set_account_id(profile.account_id)
        except Exception as error:
            profile = None
            logger.error("Runtime profile validation failed: %s", error)
        # --- Startup Reconciliation ---
        reconciliation_service: ReconciliationService | None = None
        if profile is not None and container.reconciliation_barrier is not None:
            reconciliation_service = ReconciliationService(
                engine=container.recovery,
                reconciler=RecoveryReconciler(),
                adapter=container.broker,
                position_manager=container.execution.position_manager,
                account_id=profile.account_id,
                barrier=container.reconciliation_barrier,
                logger=logger,
            )
            logger.info("Running startup reconciliation ...")
            await reconciliation_service.run_startup()
            logger.info(
                "Reconciliation barrier after startup: cleared=%s reason=%s",
                container.reconciliation_barrier.cleared,
                container.reconciliation_barrier.failure_reason or "none",
            )
        account_risk = _DemoAccountRiskProvider(container.broker, profile, logger)
        validator = RuntimeReadinessValidator(container.broker, profile, container.strategies,
                                              account_risk=account_risk, scheduler=container.scheduler,
                                              context_ready=profile is not None,
                                              reconciliation_barrier=container.reconciliation_barrier,
                                              symbol_readiness_provider=(
                                                  (lambda: probe_configured_symbols(container.broker, profile))
                                                  if profile is not None else None
                                              ))
        readiness = await validator.validate()
        logger.info("%s", readiness.render())
        aic_runtime = None
        if profile is not None:
            try:
                aic_runtime = await build_aic_runtime(root, container, profile, logger)
            except Exception:
                logger.exception("AUREX Intelligence Core composition failed; trading runtime remains isolated.")
        def current_profile():
            try:
                return _profile_with_env_notifications(load_runtime_profile(root / "config" / "runtime_profile.json"), env)
            except Exception:
                return profile
        if profile is not None:
            strategy_guard = StrategyLossCircuitBreaker(
                container.knowledge,
                profile.account_id,
                loss_limit=profile.strategy_loss_limit,
                pause_duration=timedelta(minutes=profile.strategy_pause_minutes),
                logger=logger,
            )
            strategy_guard.refresh()
        async def account_type():
            report = await container.broker.inspect_capabilities()
            return report.account.account_type or "unknown"
        async def demo_account_valid(account_id):
            current = current_profile()
            return current.account_id == account_id and await account_type() in {"demo", "contest"}
        async def live_readiness():
            return (await validator.validate()).pipeline_allowed
        async def live_accepted():
            current = current_profile()
            return any(
                state.context.get("live_execution_accepted_account") == current.account_id
                for state in telegram_states.all()
            )
        container.execution.configure_policy(
            RuntimeModeExecutionPolicy(
                current_profile,
                PaperExecutionAdapter(container.events),
                DemoExecutionAdapter(container.broker, demo_account_valid),
                LiveExecutionAdapter(container.broker, live_readiness, live_accepted),
                account_type,
            )
        )
        crypto_analyzer = (
            CryptoAnalyzer(container, current_profile, plugin_registry, logger)
            if profile is not None and plugin_registry is not None
            else None
        )
        price_alerts = None
        if crypto_analyzer is not None and env.has_secret("AUREX_TELEGRAM_TOKEN"):
            price_alerts = TelegramPriceAlertService(
                crypto_analyzer,
                telegram_states,
                TelegramBotTransport(env, "AUREX_TELEGRAM_TOKEN"),
                logger,
            )
            await container.scheduler.register(
                SchedulerJob(
                    job_id="telegram_price_alerts",
                    job_name="Telegram Price Alerts",
                    category="telegram",
                    priority=SchedulerPriority.NORMAL,
                    interval=timedelta(seconds=15),
                    timeout_seconds=20,
                    retry_limit=1,
                ),
                price_alerts.check,
            )
        tradingview_connector = TradingViewApiConnector(env)
        tradingview_datasets = ResearchDatasetService(
            ResearchDatasetRepository(container.database), tradingview_connector
        )
        research_universe = env_list(env.retrieve("AUREX_TRADINGVIEW_RESEARCH_UNIVERSE"))
        research_start = env.retrieve("AUREX_TRADINGVIEW_RESEARCH_START")
        if tradingview_connector.status().authenticated and research_universe and research_start:
            try:
                research_timeframe = Timeframe(str(env.retrieve("AUREX_TRADINGVIEW_RESEARCH_TIMEFRAME") or "M15").upper())
                parsed_start = datetime.fromisoformat(research_start.replace("Z", "+00:00"))
                parsed_start = parsed_start.replace(tzinfo=UTC) if parsed_start.tzinfo is None else parsed_start.astimezone(UTC)
                sync_requests = tuple(
                    ResearchSyncRequest(symbol=item, timeframe=research_timeframe, start=parsed_start)
                    for item in research_universe
                )
                interval_seconds = max(60, int(env.retrieve("AUREX_TRADINGVIEW_SYNC_INTERVAL_SECONDS") or "900"))
                await container.scheduler.register(
                    SchedulerJob(
                        job_id="research_tradingview_sync",
                        job_name="Authorized research-data synchronization",
                        category="research",
                        priority=SchedulerPriority.BACKGROUND,
                        interval=timedelta(seconds=interval_seconds),
                        timeout_seconds=120,
                        retry_limit=1,
                    ),
                    lambda: tradingview_datasets.sync_all(sync_requests),
                )
            except (TypeError, ValueError) as error:
                logger.warning("TradingView research scheduler configuration rejected: %s", error)
        telegram_poller = build_telegram_operator_poller(
            env,
            profile=profile,
            profile_path=root / "config" / "runtime_profile.json",
            broker=container.broker,
            execution=container.execution,
            runtime_status=lambda: _runtime_status_snapshot(readiness, current_profile()),
            broker_status=lambda: _broker_status_snapshot(container),
            scheduler_status=lambda: {"state": str(getattr(container.scheduler, "_state", "unknown"))},
            strategies_status=lambda: _strategies_status_snapshot(
                current_profile(), strategy_guard
            ),
            symbols_status=lambda: _symbols_status_snapshot(current_profile()),
            risk_status=lambda: _risk_status_snapshot(current_profile()),
            news_status=lambda: _news_status_snapshot(current_profile()),
            charts_status=lambda: _charts_status_snapshot(current_profile()),
            trades_status=lambda: _trades_status_snapshot(
                root, container.broker, current_profile(), container
            ),
            reports_status=lambda: _reports_status_snapshot(root),
            notifications_status=lambda: _notifications_status_snapshot(env),
            readiness_validator=validator,
            pause=container.scheduler.pause,
            resume=container.scheduler.resume,
            stop=stop.set,
            logger=logger,
            aic_status=lambda: aic_runtime.status() if aic_runtime else {"Status": "Unavailable"},
            memory_status=lambda: aic_runtime.memory_status() if aic_runtime else {"Status": "Unavailable"},
            pattern_status=lambda: aic_runtime.pattern_status() if aic_runtime else {"Status": "Unavailable"},
            replay_status=lambda: aic_runtime.replay_status() if aic_runtime else {"Status": "Unavailable"},
            aic_runtime=aic_runtime,
            states=telegram_states,
            dashboard=telegram_dashboard,
            root=root,
            startup_status=lambda: _compact_startup_status(
                readiness, current_profile(), container, aic_runtime, root
            ),
            manual_order_prepare=lambda payload: _prepare_manual_order(
                payload, container, current_profile()
            ),
            manual_order_execute=lambda payload: _execute_manual_order(
                payload, container, current_profile()
            ),
            crypto_analyzer=crypto_analyzer,
            price_alert_create=(
                lambda payload: price_alerts.create(
                    payload["chat_id"], payload["symbol"], payload["target"]
                )
            ) if price_alerts is not None else None,
            plugin_registry=plugin_registry,
            tradingview_service=TradingViewTelegramService(tradingview_connector, tradingview_datasets),
        )
        if telegram_poller is not None:
            telegram_task = asyncio.create_task(telegram_poller.run())
        if readiness.pipeline_allowed and profile is not None and plugin_registry is not None:
            container.trading_pipeline = _compose_trading_pipeline(
                current_profile,
                container,
                plugin_registry,
                account_risk,
                strategy_guard,
            )
        if readiness.pipeline_allowed and profile is not None and market_adapter is not None:
            await container.scheduler.register(
                SchedulerJob(
                    job_id="market_refresh",
                    job_name="Live Market Refresh",
                    category="market_data",
                    priority=SchedulerPriority.HIGH,
                    interval=timedelta(seconds=profile.market_polling_interval),
                    timeout_seconds=10,
                    retry_limit=1,
                ),
                _market_refresh_handler(
                    container, market_adapter, profile, logger
                ),
            )
            strategy_timeframes = tuple(
                dict.fromkeys(
                    (
                        *profile.enabled_timeframes,
                        Timeframe.M1,
                        Timeframe.M5,
                        Timeframe.M15,
                        Timeframe.H1,
                        Timeframe.H4,
                        Timeframe.D1,
                    )
                )
            )
            historical_timeframes = tuple(
                timeframe
                for timeframe in strategy_timeframes
                if timeframe not in {Timeframe.M1, Timeframe.M5}
            )
            await container.scheduler.register(
                SchedulerJob(
                    job_id="strategy_market_sync",
                    job_name="Strategy Market Synchronization",
                    category="market_data",
                    priority=SchedulerPriority.HIGH,
                    interval=timedelta(seconds=profile.structure_update_interval),
                    timeout_seconds=10,
                    retry_limit=1,
                ),
                StructureUpdateHandler(
                    container.market_cache,
                    container.structure,
                    tuple(getattr(container, "runtime_ready_symbols", ()) or profile.enabled_symbols),
                    strategy_timeframes,
                    profile.account_id,
                    adapter=market_adapter,
                    historical_timeframes=historical_timeframes,
                    historical_refresh_seconds=15.0,
                ),
            )
        # --- Continuous Reconciliation Job ---
        if reconciliation_service is not None and container.broker.is_connected:
            _reconciliation_interval = float(
                (profile.recovery_settings or {}).get("reconciliation_interval_seconds", 60)
                if profile is not None
                else 60
            )
            await container.scheduler.register(
                SchedulerJob(
                    job_id="position_reconciliation",
                    job_name="Position Reconciliation",
                    category="recovery",
                    priority=SchedulerPriority.HIGH,
                    interval=timedelta(seconds=_reconciliation_interval),
                    timeout_seconds=35,
                    retry_limit=0,
                ),
                reconciliation_service.run_cycle,
            )
            logger.info(
                "Continuous reconciliation job registered (interval=%.0fs).",
                _reconciliation_interval,
            )
        # Monitoring scheduler starts regardless; strategy handlers are registered only by
        # the profile-aware runtime composition when pipeline_allowed is true.
        await lifecycle.start_scheduler(
            profile.strategy_evaluation_interval if profile is not None else 1.0
        )
        await asyncio.sleep(0)
        active_profile = current_profile()
        if _position_limit_breached(account_risk.last_snapshot, active_profile.risk_policy):
            await container.scheduler.pause()
            logger.critical(
                "Automated strategy execution paused: connected MT5 positions exceed the configured portfolio limits."
            )
        if telegram_poller is not None:
            await telegram_poller.refresh_startup()
        logger.info("AUREX runtime started; awaiting shutdown signal.")
        await stop.wait()
    except Exception:
        logger.exception("AUREX runtime startup failed.")
        raise
    finally:
        if telegram_task is not None:
            telegram_task.cancel()
            try:
                await telegram_task
            except asyncio.CancelledError:
                pass
        await lifecycle.shutdown()
        logger.info("AUREX runtime stopped cleanly.")


def main() -> None:
    """Console-compatible entry point."""
    asyncio.run(run())


def _profile_with_env_notifications(profile, env: EnvSecretProvider):
    chat_ids = env_list(env.retrieve("AUREX_TELEGRAM_ADMIN_CHAT_IDS"))
    if not env.has_secret("AUREX_TELEGRAM_TOKEN") or not chat_ids:
        return profile
    return profile.model_copy(
        update={
            "notification_configuration": NotificationConfiguration(
                enabled=True,
                chat_ids=chat_ids,
                retries=profile.notification_configuration.retries,
                silent=profile.notification_configuration.silent,
                critical_only=profile.notification_configuration.critical_only,
                categories=profile.notification_configuration.categories,
                trade_alerts=profile.notification_configuration.trade_alerts,
                system_alerts=profile.notification_configuration.system_alerts,
                chart_alerts=profile.notification_configuration.chart_alerts,
                daily_digest=profile.notification_configuration.daily_digest,
            )
        }
    )


def _register_runtime_notifications(container, configuration: NotificationConfiguration, env: EnvSecretProvider, logger: logging.Logger, states=None, dashboard=None) -> None:
    if getattr(container, "_aurex_telegram_notifications_registered", False):
        return
    if not configuration.enabled or not configuration.chat_ids or not env.has_secret("AUREX_TELEGRAM_TOKEN"):
        logger.info("Runtime trade notifications disabled; Telegram token or chat IDs unavailable.")
        return
    policy = NotificationPolicy()
    subscriber = NotificationSubscriber(
        TelegramNotificationSender(
            TelegramBotTransport(env, "AUREX_TELEGRAM_TOKEN"), configuration, logger,
            policy=policy, states=states, dashboard=dashboard,
        ),
        NotificationFormatter(policy),
    )
    for event_name in (
        "execution.completed",
        "execution.failed",
        "runtime.pipeline.failed",
        "risk.rejected",
        "position.closed",
        "broker.disconnected",
        "report.daily.generated",
    ):
        container.events.subscribe(event_name, subscriber.handle)
    container._aurex_telegram_notifications_registered = True


class _ThrottledNotificationHandler:
    def __init__(self, subscriber: NotificationSubscriber, window: timedelta) -> None:
        self.subscriber = subscriber
        self.window = window
        self._last_sent: dict[tuple[str, str, str], datetime] = {}

    async def handle(self, event) -> None:
        reasons = ",".join(event.payload.get("reasons") or ())
        key = (str(event.event_type), str(event.payload.get("symbol")), reasons)
        now = datetime.now(UTC)
        last = self._last_sent.get(key)
        if last and now - last < self.window:
            return
        self._last_sent[key] = now
        await self.subscriber.handle(event)


async def _send_startup_telegram(env: EnvSecretProvider, readiness_report: str, logger: logging.Logger) -> None:
    """Compatibility shim; startup now refreshes the persistent dashboard."""
    token_key = "AUREX_TELEGRAM_TOKEN"
    chat_ids = env_list(env.retrieve("AUREX_TELEGRAM_ADMIN_CHAT_IDS"))
    if not env.has_secret(token_key) or not chat_ids:
        logger.info("Telegram startup notification skipped; token or chat IDs unavailable.")
        return
    logger.debug("Legacy startup Telegram push suppressed; readiness is displayed on dashboard.")


async def _compact_startup_status(readiness, profile, container, aic_runtime, root):
    mt5 = "Connected" if container.broker.is_connected else "Disconnected"
    scheduler = str(getattr(container.scheduler, "_state", "unknown")).split(".")[-1].title()
    positions = 0
    if profile and container.broker.is_connected:
        try:
            positions = len(await container.broker.positions(profile.account_id))
        except Exception:
            positions = 0
    return {
        "Runtime": "Online" if readiness.monitoring_allowed else "Degraded",
        "MT5": mt5,
        "Mode": profile.runtime_mode.title() if profile else "Unavailable",
        "Scheduler": scheduler,
        "AIC": "Ready" if aic_runtime else "Unavailable",
        "Open Positions": positions,
        "Errors": _recent_error_count(root),
    }


def _recent_error_count(root: Path) -> int:
    log = root / "logs" / "application" / "aurex.jsonl"
    if not log.exists():
        return 0
    cutoff = datetime.now(UTC) - timedelta(days=1)
    count = 0
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-2000:]:
        try:
            item = json.loads(line)
            if item.get("level") in {"ERROR", "CRITICAL"} and datetime.fromisoformat(item["timestamp"]) >= cutoff:
                count += 1
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            continue
    return count


def _runtime_status_snapshot(readiness, profile):
    return {
        "Runtime": "Ready" if readiness.pipeline_allowed else "Monitoring",
        "Mode": profile.runtime_mode.upper() if profile else "Unknown",
        "Symbols": ", ".join(profile.enabled_symbols) if profile else "None",
        "Strategies": len(profile.enabled_strategy_plugins) if profile else 0,
        "Updated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


async def _broker_status_snapshot(container):
    if not container.broker.is_connected:
        return {"Connected": False}
    report = await container.broker.inspect_capabilities()
    return {
        "Connected": True,
        "Broker": report.broker_name,
        "Server": report.broker_server,
        "Account": mask_reference(report.account.account_number),
        "Account Type": (report.account.account_type or "unknown").title(),
        "Leverage": f"1:{report.account.leverage}" if report.account.leverage else "Unavailable",
        "Trade Allowed": report.account.trading_allowed,
        "Expert Trading": report.account.expert_trading_allowed,
        "Balance": compact_decimal(report.account.balance),
        "Equity": compact_decimal(report.account.equity),
        "Free Margin": compact_decimal(report.account.free_margin),
    }


def _strategies_status_snapshot(profile, strategy_guard=None):
    if profile is None:
        return {"Status": "Profile unavailable"}
    enabled = tuple(profile.enabled_strategy_plugins)
    paused = strategy_guard.paused_strategies() if strategy_guard is not None else ()
    paused_text = ", ".join(
        f"{item['strategy_id']} ({item['remaining_minutes']}m)" for item in paused
    ) or "None"
    return {
        "Enabled": len(enabled),
        "Disabled": len(profile.disabled_strategies),
        "Maximum": "Unlimited" if profile.maximum_enabled_strategies == 0 else profile.maximum_enabled_strategies,
        "Temporary Pause Rule": (
            f"{profile.strategy_loss_limit} consecutive losses / "
            f"{profile.strategy_pause_minutes} minutes"
        ),
        "Temporarily Paused": paused_text,
        "Active Set": ", ".join(enabled[:6]) + ("..." if len(enabled) > 6 else ""),
    }


def _symbols_status_snapshot(profile):
    if profile is None:
        return {"Status": "Profile unavailable"}
    mappings = [
        f"{symbol}->{profile.symbol_configuration.get(symbol, {}).get('broker_symbol', symbol)}"
        for symbol in profile.enabled_symbols
    ]
    return {
        "Enabled": ", ".join(profile.enabled_symbols),
        "Timeframes": ", ".join(str(item) for item in profile.enabled_timeframes),
        "Broker Map": ", ".join(mappings),
    }


def _risk_status_snapshot(profile):
    if profile is None:
        return {"Status": "Profile unavailable"}
    policy = profile.risk_policy
    return {
        "Risk Per Trade": f"{compact_decimal(policy.risk_per_trade_percent)}%",
        "Daily Limit": f"{compact_decimal(policy.max_daily_risk_percent)}%",
        "Weekly Limit": f"{compact_decimal(policy.max_weekly_loss_percent)}%",
        "Monthly Limit": f"{compact_decimal(policy.max_monthly_loss_percent)}%",
        "Fixed Volume": compact_decimal(policy.fixed_lot),
        "Leverage Ceiling": f"{compact_decimal(policy.max_leverage_utilization_percent)}%",
        "Max Positions": policy.max_positions,
    }


def _news_status_snapshot(profile):
    if profile is None:
        return {"Status": "Profile unavailable"}
    return {
        "Status": "Configured",
        "Require News Allowed": profile.risk_policy.require_news_allowed,
        "Settings": profile.news_filter or "No custom overrides",
    }


def _charts_status_snapshot(profile):
    if profile is None:
        return {"Status": "Profile unavailable"}
    return {
        "Status": "Ready",
        "Symbols": ", ".join(profile.enabled_symbols),
        "Timeframes": ", ".join(str(item) for item in profile.enabled_timeframes),
    }


def _reports_status_snapshot(root: Path):
    report_dir = root / "reports"
    return {
        "Status": "Ready",
        "Folder": str(report_dir),
        "Delivery": "Telegram report hooks configured",
    }


def _notifications_status_snapshot(env: EnvSecretProvider):
    return {
        "Telegram": "Configured" if env.has_secret("AUREX_TELEGRAM_TOKEN") else "Missing token",
        "Admin Chats": len(env_list(env.retrieve("AUREX_TELEGRAM_ADMIN_CHAT_IDS"))),
        "Startup Alerts": "Enabled",
    }


async def _trades_status_snapshot(root: Path, broker=None, profile=None, container=None):
    database = root / "data" / "database" / "aurex.db"
    if not database.exists():
        return {"Status": "No execution database yet"}
    import sqlite3

    accepted = []
    rejected = []
    risk_reasons = Counter()
    uri = f"file:{database.resolve().as_posix()}?mode=ro&immutable=1"
    with sqlite3.connect(uri, uri=True, timeout=2) as connection:
        connection.row_factory = sqlite3.Row
        records = connection.execute(
            """
            select category, observed_at, payload_json
            from knowledge_records
            where category in ('execution_history', 'risk_decision')
            order by record_id desc
            limit 100
            """
        ).fetchall()
    for record in records:
        payload = json.loads(record["payload_json"])
        if record["category"] == "execution_history":
            result = payload.get("result", {})
            broker_response = result.get("broker_response") or {}
            request = broker_response.get("request") or []
            item = _trade_journal_item(record["observed_at"], payload, result, broker_response, request)
            if str(result.get("status")) in {"open", "pending"}:
                accepted.append(item)
            else:
                rejected.append(item)
        else:
            decision = payload.get("decision", {})
            risk_reasons.update(decision.get("rejection_reasons") or ())

    open_positions = "Unavailable"
    if broker is not None and profile is not None:
        try:
            positions = await broker.positions(profile.account_id)
            open_positions = sum(
                1 for position in positions if "AUREX" in str(position.get("comment", "")).upper()
            )
        except Exception:
            pass
    latest = "\n\n".join(accepted[:4]) if accepted else "No broker-accepted orders recorded."
    summary = f"{len(accepted)} accepted | {len(rejected)} rejected"
    risk_summary = "No recent blocks"
    if risk_reasons:
        reason, count = risk_reasons.most_common(1)[0]
        risk_summary = f"{sum(risk_reasons.values())} blocked | Top reason: {_human_label(reason)} ({count})"
    pipeline = getattr(container, "trading_pipeline", None) if container is not None else None
    last_result = getattr(pipeline, "last_result", None)
    if last_result is None:
        cycle = "Waiting for the first strategy cycle"
    else:
        cycle = (
            f"{len(last_result.proposals)} setup(s), "
            f"{len(last_result.ai_approved)} AI-approved, "
            f"{len(last_result.risk_approved)} risk-approved, "
            f"{len(last_result.executions)} execution(s)"
        )
    strategy_errors = len(getattr(pipeline, "last_strategy_errors", ())) if pipeline else 0
    return {
        "Open AUREX Positions": open_positions,
        "Latest Strategy Cycle": cycle,
        "Strategy Errors": strategy_errors,
        "Execution Journal": summary,
        "Latest Accepted Orders": latest,
        "Risk Filter": risk_summary,
    }


def _trade_journal_item(observed_at, payload, result, broker_response, request):
    symbol = request[3] if len(request) > 3 else "Unknown"
    order_type = request[1] if len(request) > 1 else None
    direction = {0: "BUY", 1: "SELL"}.get(order_type, "TRADE")
    volume = broker_response.get("filled_volume") or (request[4] if len(request) > 4 else "?")
    price = (result.get("fill") or {}).get("price") or broker_response.get("fill_price")
    order_id = result.get("order_id") or "Unavailable"
    strategy = _human_label(payload.get("strategy") or "Unknown")
    timestamp = _human_timestamp(observed_at)
    price_text = f" @ {compact_decimal(price)}" if price not in (None, "") else ""
    return (
        f"ACCEPTED | {symbol} {direction}\n"
        f"{compact_decimal(volume)} lot{price_text} | {timestamp}\n"
        f"Order #{order_id} | {strategy}"
    )


def _human_timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(UTC).strftime("%d %b, %H:%M UTC")
    except (TypeError, ValueError):
        return str(value)


def _human_label(value):
    return str(value).replace("_", " ").strip().title()


async def _load_strategy_plugins(profile, container):
    """Discover packaged strategy plugins and register only profile-enabled ones."""
    service = PluginDiscoveryService(
        PluginLoader(),
        PluginRegistry(PluginCompatibilityChecker()),
        container.strategies,
        container.events,
        container.metrics,
    )
    await service.load(
        RuntimeStrategyConfiguration(
            enabled_strategies=profile.enabled_strategy_plugins,
            disabled_strategies=profile.disabled_strategies,
            execution_modes=("live" if profile.runtime_mode == "production" else profile.runtime_mode,),
            priority_overrides=profile.strategy_priority_overrides,
            maximum_enabled_strategies=profile.maximum_enabled_strategies,
            default_strategy_state=profile.default_strategy_state,
        )
    )
    return service.registry


async def _seed_market_state(profile, container):
    report = await container.broker.inspect_capabilities()
    discovered = {item.canonical_symbol: item for item in report.symbols}
    status = await probe_configured_symbols(container.broker, profile)
    mapping = ready_mapping(status)
    container.runtime_symbol_readiness = status
    container.runtime_ready_symbols = tuple(mapping)
    for symbol in profile.enabled_symbols:
        spec = discovered.get(symbol)
        settings = profile.symbol_configuration.get(symbol, {})
        configured = settings.get("broker_symbol")
        if configured:
            spec = next((item for item in report.symbols if item.broker_symbol == configured), None)
        if spec and symbol in mapping:
            if settings.get("min_volume") is not None:
                spec = spec.model_copy(update={"min_volume": Decimal(str(settings["min_volume"]))})
            container.market_cache.set_metadata(spec)
        logging.getLogger("aurex.runtime").info(
            "LOGICAL SYMBOL %s -> BROKER SYMBOL %s: %s",
            symbol, mapping.get(symbol) or configured or "unresolved",
            next((item.detail for item in status if item.logical_symbol == symbol), "unavailable"),
        )
    if not mapping:
        return None
    adapter = MT5MarketDataAdapter(container.mt5_gateway, mapping)
    for symbol in mapping:
        await container.market.poll_once(adapter, (symbol,), profile.account_id)
        seed_timeframes = tuple(dict.fromkeys((*profile.enabled_timeframes, Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1)))
        for timeframe in seed_timeframes:
            candles = await adapter.historical_candles(symbol, timeframe, 230)
            closed_candles = candles[:-1]
            for candle in closed_candles:
                container.market_cache.append_closed_candle(candle)
            for candle in closed_candles[-10:]:
                try:
                    await container.structure.process(candle, profile.account_id)
                except ValueError:
                    continue
    return adapter


def _market_refresh_handler(container, adapter, profile, logger):
    reported_ready = False

    async def refresh():
        nonlocal reported_ready
        status = await probe_configured_symbols(container.broker, profile)
        symbols = tuple(item.logical_symbol for item in status if item.ready)
        container.runtime_symbol_readiness = status
        container.runtime_ready_symbols = symbols
        if not symbols:
            logger.warning("No configured symbols are currently ready; market refresh remains idle.")
            return
        accepted = await container.market.poll_with_recovery(adapter, symbols, profile.account_id)
        if not reported_ready and accepted > 0:
            logger.info(
                "Live market refresh active: %d/%d quote(s) accepted.",
                accepted,
                len(symbols),
            )
            reported_ready = True

    return refresh


async def _run_read_only_preflight(profile, container, logger):
    """Collect safe terminal/market timings and persist the server profile."""
    operations = {
        "mt5_terminal_info": container.mt5_gateway.terminal_info,
        "mt5_account_info": container.mt5_gateway.account_info,
    }
    ready = tuple(getattr(container, "runtime_ready_symbols", ()))
    if ready:
        broker_symbol = next(
            item.broker_symbol for item in getattr(container, "runtime_symbol_readiness", ())
            if item.logical_symbol == ready[0] and item.broker_symbol
        )
        operations["market_data_tick"] = lambda: container.mt5_gateway.market_tick(broker_symbol)
    profile = await ReadOnlyLatencyProfiler(container.metrics, container.knowledge).measure(
        operations, samples=5, account_id=profile.account_id
    )
    logger.info("Read-only latency profile: %s", profile.as_dict())


def _compose_trading_pipeline(
    profile_provider,
    container,
    plugin_registry,
    account_risk,
    strategy_guard=None,
):
    profile = profile_provider() if callable(profile_provider) else profile_provider
    market_status = lambda symbol: _market_snapshot(symbol, container)
    data = StrategyMarketDataProvider(
        container.market_cache,
        market_status,
        lambda symbol, timeframe: container.structure.state(symbol, timeframe),
        StrategySessionProvider(market_status, SessionCalendar()),
    )

    async def context_factory(plugin=None, proposal=None):
        current = profile_provider() if callable(profile_provider) else profile
        if proposal is None:
            from aurex.core.contracts.strategy import StrategyContext
            return StrategyContext(
                evaluation_time=datetime.now(UTC),
                profile_name=current.profile_name,
                enabled_symbols=list(getattr(container, "runtime_ready_symbols", ()) or current.enabled_symbols),
                market_data=data,
            )
        symbol = container.market_cache.metadata(proposal.symbol)
        market = market_status(proposal.symbol)
        tick = container.market_cache.latest_tick(proposal.symbol)
        return {
            "correlation_id": proposal.correlation_id or "runtime",
            "account_id": current.account_id,
            "timeframe": proposal.timeframe or current.enabled_timeframes[0],
            "market": market,
            "symbol": symbol,
            "spread": tick.spread if tick else Decimal(0),
            "max_acceptable_spread": Decimal(999999),
            "schedule_allowed": True,
            "news_allowed": True,
            "structure": container.structure.state(proposal.symbol, proposal.timeframe or current.enabled_timeframes[0]),
        }

    async def risk_request_factory(proposal, decision, context):
        current = profile_provider() if callable(profile_provider) else profile
        await account_risk.refresh(current.account_id)
        # For limit entries, validate SL/TP against the limit price (actual entry),
        # not the current market price. This prevents false "Invalid stops" rejections.
        entry_type = str(proposal.metadata.get("entry_type", "market"))
        limit_price = proposal.metadata.get("limit_price")
        risk_entry = (
            Decimal(str(limit_price))
            if entry_type == "limit" and limit_price and Decimal(str(limit_price)) > 0
            else Decimal(str(proposal.entry_price))
        )
        return (
            RiskRequest(
                proposal=proposal,
                timeframe=Timeframe(str(context["timeframe"])),
                entry_price=risk_entry,
                stop_loss=Decimal(str(proposal.stop_loss)),
                take_profit=Decimal(str(proposal.take_profit)),
                ai_decision=decision,
                structure=context.get("structure"),
                market=context["market"],
                symbol=context["symbol"],
                spread=Decimal(str(context["spread"])),
            ),
            _account_snapshot_from_provider(account_risk, current.account_id),
            current.risk_policy,
        )

    def execution_request_factory(proposal, decision, risk_decision, context):
        current = profile_provider() if callable(profile_provider) else profile
        request_correlation = proposal.correlation_id or new_correlation_id()
        direction = str(proposal.direction).upper()
        entry_type = str(proposal.metadata.get("entry_type", "market"))
        is_limit = entry_type == "limit"
        order_type = (
            OrderType.BUY_LIMIT if direction == "BUY" else OrderType.SELL_LIMIT
            if is_limit else OrderType.BUY if direction == "BUY" else OrderType.SELL
        )
        limit_price = proposal.metadata.get("limit_price")
        requested = Decimal(str(limit_price)) if is_limit and limit_price and Decimal(str(limit_price)) > 0 else Decimal(str(proposal.entry_price))
        return ExecutionRequest(
            request_id=request_correlation,
            account_id=current.account_id,
            proposal=proposal,
            ai_decision=decision,
            risk_decision=risk_decision,
            symbol=context["symbol"],
            market=context["market"],
            order_type=order_type,
            requested_price=requested,
            correlation_id=request_correlation,
        )

    return RuntimeTradingPipeline(
        plugin_registry,
        StrategyCoordinator(
            profile.strategy_priority_overrides,
            max_per_symbol=profile.risk_policy.max_positions_per_symbol,
            metrics=container.metrics,
        ),
        NewsFilter(type("NewsProvider", (), {"events": lambda self: ()})(), NewsFilterConfiguration()),
        AdaptiveEngine(
            AdaptiveHistory(),
            AdaptiveConfiguration(
                minimum_confidence=0.1,
                maximum_simultaneous_accepted_proposals=profile.risk_policy.max_positions,
            ),
            None,
            container.metrics,
        ),
        container.ai,
        container.risk,
        container.execution,
        context_factory,
        risk_request_factory,
        execution_request_factory,
        container.events,
        container.metrics,
        strategy_guard=strategy_guard,
    )


async def _refresh_manual_symbol_readiness(container, profile, symbol):
    """Refresh one configured symbol before any operator order path."""
    try:
        status = await probe_configured_symbols(container.broker, profile)
    except Exception as error:
        return None, f"Symbol readiness could not be verified: {error}"
    container.runtime_symbol_readiness = status
    container.runtime_ready_symbols = tuple(ready_mapping(status))
    item = next((entry for entry in status if entry.logical_symbol == symbol), None)
    if item is None:
        return None, f"{symbol} is not configured for this runtime profile."
    if not item.ready:
        return item, f"{symbol} is currently blocked: {item.detail}."
    return item, None


async def _prepare_manual_order(payload, container, profile):
    symbol = str(payload.get("symbol") or "").upper()
    direction = str(payload.get("direction") or "").upper()
    if symbol not in profile.enabled_symbols:
        return {"prepared": False, "reason": f"{symbol or 'The requested symbol'} is not enabled."}
    _, readiness_error = await _refresh_manual_symbol_readiness(container, profile, symbol)
    if readiness_error:
        return {"prepared": False, "reason": readiness_error}
    if direction not in {"BUY", "SELL"}:
        return {"prepared": False, "reason": "Specify BUY or SELL."}
    try:
        timeframe = Timeframe(str(payload.get("timeframe") or "M5"))
    except ValueError:
        return {"prepared": False, "reason": "The requested timeframe is not supported."}
    tick = container.market_cache.latest_tick(symbol)
    capability = container.market_cache.metadata(symbol)
    candles = container.market_cache.candles(symbol, timeframe, 30)
    if capability is not None and len(candles) < 15:
        adapter = MT5MarketDataAdapter(
            container.mt5_gateway, {symbol: capability.broker_symbol}
        )
        candles = tuple(await adapter.historical_candles(symbol, timeframe, 30))
        for candle in candles:
            container.market_cache.append_closed_candle(candle)
    atr = IndicatorCalculator.atr(candles, 14)
    if tick is None or capability is None or atr is None or atr <= 0:
        return {
            "prepared": False,
            "reason": f"A current quote and at least 15 {timeframe} candles are required.",
        }
    entry = tick.ask if direction == "BUY" else tick.bid
    stop_loss = entry - atr if direction == "BUY" else entry + atr
    take_profit = entry + atr * Decimal(2) if direction == "BUY" else entry - atr * Decimal(2)
    quantum = Decimal(1).scaleb(-capability.digits)
    policy = profile.risk_policy
    try:
        multiplier = Decimal(str(payload.get("lot_multiplier") or "1"))
    except (ArithmeticError, ValueError):
        multiplier = Decimal(1)
    requested_lot_value = payload.get("requested_lot")
    if requested_lot_value is not None:
        if str(policy.sizing_mode) != "fixed_lot":
            return {
                "prepared": False,
                "reason": "An exact lot request requires the fixed-lot sizing mode.",
            }
        try:
            requested_lot = Decimal(str(requested_lot_value))
        except (ArithmeticError, ValueError):
            return {"prepared": False, "reason": "The requested lot size is invalid."}
        multiplier = requested_lot / policy.fixed_lot if policy.fixed_lot else Decimal(0)
    else:
        requested_lot = policy.fixed_lot * multiplier
    if requested_lot <= 0 or multiplier <= 0:
        return {"prepared": False, "reason": "Lot size must be above 0."}
    if capability.min_volume and requested_lot < capability.min_volume:
        return {
            "prepared": False,
            "reason": f"The broker minimum for {symbol} is {compact_decimal(capability.min_volume)} lot.",
        }
    if capability.max_volume and requested_lot > capability.max_volume:
        return {
            "prepared": False,
            "reason": f"The broker maximum for {symbol} is {compact_decimal(capability.max_volume)} lots.",
        }
    if capability.volume_step and requested_lot % capability.volume_step != 0:
        return {
            "prepared": False,
            "reason": f"Lot size must use the broker step of {compact_decimal(capability.volume_step)}.",
        }
    volume = (
        f"fixed lot {compact_decimal(requested_lot)} ({compact_decimal(multiplier)}x)"
        if str(policy.sizing_mode) == "fixed_lot"
        else f"{policy.sizing_mode} sizing"
    )
    return {
        "prepared": True,
        "symbol": symbol,
        "direction": direction.lower(),
        "timeframe": timeframe.value,
        "entry": str(entry.quantize(quantum)),
        "stop_loss": str(stop_loss.quantize(quantum)),
        "take_profit": str(take_profit.quantize(quantum)),
        "volume": volume,
        "lot_multiplier": str(multiplier),
        "requested_lot": str(requested_lot),
    }


async def _execute_manual_order(payload, container, profile):
    symbol = str(payload.get("symbol") or "").upper()
    if symbol not in profile.enabled_symbols:
        return {
            "success": False,
            "title": "Order rejected",
            "message": f"{symbol or 'The requested symbol'} is not enabled; no order was submitted.",
        }
    _, readiness_error = await _refresh_manual_symbol_readiness(container, profile, symbol)
    if readiness_error:
        return {
            "success": False,
            "title": "Order rejected",
            "message": f"{readiness_error} No order was submitted.",
        }
    pipeline = getattr(container, "trading_pipeline", None)
    if pipeline is None:
        return {
            "success": False,
            "title": "Order rejected",
            "message": "The trading pipeline is not ready. Open Dashboard to review the failed readiness gate; no order was submitted.",
        }
    proposal = TradeProposal(
        strategy_id="telegram_manual_order",
        symbol=str(payload["symbol"]),
        direction=str(payload["direction"]).upper(),
        rationale="Operator-confirmed Telegram order using current quote and ATR risk levels.",
        confidence_hint=0.5,
        correlation_id=str(payload.get("idempotency_key") or new_correlation_id()),
        timestamp=datetime.now(UTC),
        timeframe=str(payload["timeframe"]),
        entry_price=float(payload["entry"]),
        stop_loss=float(payload["stop_loss"]),
        take_profit=float(payload["take_profit"]),
        metadata={
            "source": "telegram",
            "operator_confirmed": True,
            "lot_multiplier": str(payload.get("lot_multiplier") or "1"),
        },
    )
    result = await pipeline.execute_manual(proposal)
    stage = str(result.get("stage") or "unknown").upper()
    status = str(result.get("status") or "unknown").upper()
    if status == "REJECTED":
        reasons = ", ".join(
            str(item).replace("_", " ") for item in result.get("reasons", ())
        )
        detail = reasons or str(result.get("explanation") or "No reason was returned.")
        message = f"Rejected by {stage}: {detail}"
        suggested_command = None
        safe_lot = Decimal(str(result.get("safe_lot") or "0"))
        requested_lot = Decimal(str(result.get("requested_lot") or "0"))
        if "max_risk_per_trade" in result.get("reasons", ()) and safe_lot > 0:
            message += (
                f"\n\nRequested: {compact_decimal(requested_lot)} lot"
                f" ({result.get('requested_risk_percent')}% / {result.get('requested_risk_money')})"
                f"\nAllowed: {result.get('max_risk_percent')}% / {result.get('max_risk_money')}"
                f"\nMaximum safe lot for this stop: {compact_decimal(safe_lot)}"
            )
            suggested_command = (
                f"{proposal.direction.title()} {proposal.symbol} {proposal.timeframe} "
                f"with {compact_decimal(safe_lot)} lot"
            )
        message += "\n\nNo order was submitted."
        response = {
            "success": False,
            "title": "Order rejected",
            "message": message,
        }
        if suggested_command:
            response["suggested_command"] = suggested_command
            response["safe_lot"] = compact_decimal(safe_lot)
        return response
    return {
        "success": status in {"OPEN", "PENDING", "FILLED", "ACCEPTED"},
        "title": f"Order {status.lower()}",
        "message": (
        f"Broker status: {status}.\n"
        f"Symbol: {proposal.symbol} {proposal.direction}\n"
        f"Volume: {result.get('volume')}\n"
        f"Fill: {result.get('price')}\n"
        f"SL: {result.get('stop_loss')} | TP: {result.get('take_profit')}\n"
        f"Order: #{result.get('order_id')} | Position: #{result.get('position_id')}"
        ),
    }


def _market_snapshot(symbol: str, container) -> MarketIntelligenceSnapshot:
    tick = container.market_cache.latest_tick(symbol)
    spec = container.market_cache.metadata(symbol)
    return MarketIntelligenceSnapshot(
        symbol=symbol,
        observed_at=datetime.now(UTC),
        asset_class=spec.asset_class if spec else "cfd",
        market_available=tick is not None,
        session_open=True,
        continuous_market=bool(spec and spec.continuous_market),
        health=MarketHealth.HEALTHY if tick else MarketHealth.UNAVAILABLE,
        activity=MarketActivity.ACTIVE if tick else MarketActivity.UNAVAILABLE,
    )


def _account_snapshot_from_provider(provider, account_id):
    return provider.last_snapshot


def _position_limit_breached(snapshot, policy) -> bool:
    if snapshot is None:
        return False
    positions = tuple(snapshot.positions)
    if len(positions) >= policy.max_positions:
        return True
    symbols = Counter(position.symbol for position in positions)
    if any(count >= policy.max_positions_per_symbol for count in symbols.values()):
        return True
    asset_classes = Counter(position.asset_class for position in positions)
    return any(count >= policy.max_positions_per_asset_class for count in asset_classes.values())


class _OperatorInitializedRiskState:
    pass


class _DemoAccountRiskProvider:
    def __init__(self, broker, profile, logger: logging.Logger) -> None:
        self.broker = broker
        self.profile = profile
        self.logger = logger
        self.last_snapshot = None
        self._baseline_logged = False

    async def readiness(self, account_id: str) -> AccountRiskReadiness:
        ready = await self.refresh(account_id)
        if not ready.ready:
            return ready
        return AccountRiskReadiness(True, self.last_snapshot, explanation="Operator-initialized broker risk baseline is active.")

    async def refresh(self, account_id: str) -> AccountRiskReadiness:
        if self.profile is None:
            return AccountRiskReadiness(False, None, ("runtime_profile",), "Runtime profile is unavailable.")
        from aurex.risk import AccountRiskSnapshot
        from aurex.risk.models import ExistingPosition
        report = await self.broker.inspect_capabilities()
        account = report.account
        if str(account.account_number or "") != str(account_id):
            return AccountRiskReadiness(False, None, ("broker_account_match",), "Connected broker account does not match the runtime profile.")
        if account.balance is None or account.equity is None or account.free_margin is None:
            return AccountRiskReadiness(False, None, ("broker_account_values",), "Broker account values are incomplete.")
        if account.balance <= 0 or account.equity <= 0:
            return AccountRiskReadiness(False, None, ("broker_account_funded",), "Broker account balance/equity must be positive before trading.")
        metadata = {item.broker_symbol: item for item in report.symbols}
        positions = []
        for item in await self.broker.positions(account_id):
            broker_symbol = str(item.get("symbol", ""))
            spec = metadata.get(broker_symbol)
            volume = Decimal(str(item.get("volume") or "0"))
            price = Decimal(str(item.get("price_open") or item.get("price_current") or "0"))
            exposure = price * volume * (spec.contract_size if spec and spec.contract_size else Decimal(1))
            positions.append(
                ExistingPosition(
                    symbol=spec.canonical_symbol if spec else broker_symbol,
                    asset_class=spec.asset_class if spec else "cfd",
                    strategy_id=str(item.get("comment") or "broker"),
                    direction="BUY" if int(item.get("type") or 0) == 0 else "SELL",
                    volume=volume,
                    exposure=exposure,
                    correlation_group=spec.canonical_symbol if spec else broker_symbol,
                )
            )
        if not self._baseline_logged:
            self.logger.warning("Using operator-initialized broker risk baseline; AUREX historical risk counters start at zero for this runtime session.")
            self._baseline_logged = True
        snapshot = AccountRiskSnapshot(
            account_id=account_id,
            balance=account.balance,
            equity=account.equity,
            free_margin=account.free_margin,
            used_margin=max(Decimal(0), account.equity - account.free_margin),
            daily_risk_used_percent=Decimal(0),
            weekly_loss_percent=Decimal(0),
            monthly_loss_percent=Decimal(0),
            peak_equity=account.equity,
            floating_drawdown_percent=Decimal(0),
            leverage=Decimal(str(account.leverage)) if account.leverage else None,
            positions=tuple(positions),
        )
        self.last_snapshot = snapshot
        return AccountRiskReadiness(True, snapshot, explanation="Operator-initialized broker risk baseline is active.")


if __name__ == "__main__":
    main()
