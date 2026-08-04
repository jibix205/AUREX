"""Non-blocking AIC composition over existing runtime events and scheduler."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aurex.aic.capture import ChartCaptureEngine
from aurex.aic.confidence import AICConfidenceEngine
from aurex.aic.institutional import InstitutionalAnalysisEngine
from aurex.aic.learning import TradeLearningEngine
from aurex.aic.memory import IntelligenceMemoryEngine, MemoryQuery
from aurex.aic.models import ChartArtifact, ChartPhase, PatternKind, TradeIntelligenceRecord
from aurex.aic.patterns import PatternDatabase
from aurex.aic.replay import TradeReplayEngine
from aurex.aic.reporting import IntelligenceReportEngine
from aurex.aic.self_improvement import SelfImprovementEngine
from aurex.aic.storage import AICStorage
from aurex.aic.vision import VisionEngine
from aurex.core.events import DomainEvent
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.broker.mt5_market_data_adapter import MT5MarketDataAdapter
from aurex.market.models import Timeframe
from aurex.scheduler import SchedulerJob, SchedulerPriority


@dataclass
class AICRuntime:
    storage: AICStorage
    capture: ChartCaptureEngine
    vision: VisionEngine
    institutional: InstitutionalAnalysisEngine
    patterns: PatternDatabase
    learning: TradeLearningEngine
    memory: IntelligenceMemoryEngine
    replay: TradeReplayEngine
    reports: IntelligenceReportEngine
    improvement: SelfImprovementEngine
    broker: object
    profile: object
    broker_name: str
    logger: logging.Logger
    _tasks: set[asyncio.Task] = field(default_factory=set)
    _charts: dict[str, list[ChartArtifact]] = field(default_factory=dict)
    _records: dict[str, TradeIntelligenceRecord] = field(default_factory=dict)
    _position_trades: dict[str, str] = field(default_factory=dict)
    events: object | None = None

    def subscribe(self, events) -> None:
        self.events = events
        events.subscribe("execution.started", self.before_entry)
        events.subscribe("execution.completed", self.trade_opened)
        events.subscribe("position.modified", self.trade_during)
        events.subscribe("position.closed", self.trade_closed)
        self.logger.info("AIC runtime event subscriptions registered")

    async def register_jobs(self, scheduler) -> None:
        now = datetime.now(UTC)
        await scheduler.register(
            SchedulerJob(
                job_id="aic_during_capture",
                job_name="AIC During-Trade Capture",
                category="analytics_snapshot",
                priority=SchedulerPriority.BACKGROUND,
                interval=timedelta(minutes=5),
                next_run=now + timedelta(minutes=5),
                timeout_seconds=120,
            ),
            self.capture_open_positions,
        )
        await scheduler.register(
            SchedulerJob(
                job_id="aic_trade_reconciliation",
                job_name="AIC Trade Reconciliation",
                category="recovery_cycle",
                priority=SchedulerPriority.LOW,
                interval=timedelta(minutes=1),
                next_run=now + timedelta(minutes=1),
                timeout_seconds=60,
            ),
            self.reconcile_closed_positions,
        )
        await scheduler.register(
            SchedulerJob(
                job_id="aic_daily_intelligence",
                job_name="AIC Daily Intelligence",
                category="daily_rollover",
                priority=SchedulerPriority.BACKGROUND,
                interval=timedelta(days=1),
                next_run=now + timedelta(days=1),
                timeout_seconds=120,
            ),
            self.daily_cycle,
        )
        self.logger.info("AIC scheduler jobs registered")

    async def before_entry(self, event) -> None:
        self._spawn(self._capture_event(event, ChartPhase.BEFORE))

    async def trade_opened(self, event) -> None:
        self._spawn(self._learn_open_trade(event))

    async def trade_during(self, event) -> None:
        self._spawn(self._capture_event(event, ChartPhase.DURING))

    async def trade_closed(self, event) -> None:
        self._spawn(self._close_from_event(event))

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        try:
            task.result()
        except Exception:
            self.logger.exception("AIC background task failed")

    async def _capture_event(self, event, phase: ChartPhase):
        payload = event.payload
        trade_id = (
            str(event.correlation_id)
            if phase is ChartPhase.BEFORE
            else str(
                payload.get("position_id")
                or payload.get("order_id")
                or payload.get("request_id")
                or event.correlation_id
            )
        )
        artifacts = await self._capture_trade(
            trade_id=trade_id,
            strategy=str(payload.get("strategy") or "runtime"),
            symbol=str(payload.get("symbol") or self.profile.enabled_symbols[0]),
            phase=phase,
        )
        self._charts.setdefault(trade_id, []).extend(artifacts)
        return artifacts

    async def _capture_trade(self, trade_id, strategy, symbol, phase):
        artifacts = []
        for timeframe in Timeframe:
            try:
                artifacts.append(
                    await self.capture.capture(
                        trade_id=trade_id,
                        account_id=self.profile.account_id,
                        broker=self.broker_name,
                        strategy=strategy,
                        symbol=symbol,
                        timeframe=timeframe,
                        phase=phase,
                    )
                )
            except (ConnectionError, KeyError, OSError, RuntimeError, ValueError) as error:
                self.logger.warning(
                    "AIC %s capture skipped for %s %s: %s", phase, symbol, timeframe, error
                )
        return tuple(artifacts)

    async def _learn_open_trade(self, event):
        payload = event.payload
        trade_id = str(payload.get("position_id") or payload.get("order_id") or event.correlation_id)
        position_id = str(payload.get("position_id") or payload.get("order_id") or "")
        artifacts = await self._capture_trade(
            trade_id,
            str(payload.get("strategy") or "runtime"),
            str(payload.get("symbol") or self.profile.enabled_symbols[0]),
            ChartPhase.DURING,
        )
        self._charts.setdefault(trade_id, []).extend(artifacts)
        primary = next((item for item in artifacts if item.timeframe is Timeframe.M5), artifacts[0] if artifacts else None)
        pattern = PatternKind.RANGE
        confidence = 0.0
        explanation = str(payload.get("explanation") or "")
        if primary is not None:
            vision = self.vision.analyze(primary)
            pattern = self.patterns.classify(vision, primary.timeframe.value)
            structure = getattr(self.capture, "structure_provider", None)
            structure_state = structure(primary.symbol, primary.timeframe) if structure else None
            analysis = self.institutional.analyze(
                trade_id=trade_id,
                account_id=self.profile.account_id,
                vision=vision,
                structure=structure_state,
                entry=self._decimal(payload.get("price")),
                stop_loss=self._decimal(payload.get("stop_loss")),
                take_profit=self._decimal(payload.get("take_profit")),
            )
            confidence = analysis.confidence_score
            explanation = "\n".join(analysis.explanation)
        charts = [
            *self._charts.pop(str(event.correlation_id), []),
            *self._charts.get(trade_id, []),
        ]
        record = TradeIntelligenceRecord(
            trade_id=trade_id,
            account_id=self.profile.account_id,
            symbol=str(payload.get("symbol") or "unknown"),
            broker=self.broker_name,
            strategy=str(payload.get("strategy") or "runtime"),
            timeframe=self._timeframe(payload.get("timeframe")),
            opened_at=event.occurred_at,
            entry=self._decimal(payload.get("price")) or Decimal("0.00000001"),
            volume=self._decimal(payload.get("volume")) or Decimal(0),
            direction=str(payload.get("direction") or "unknown"),
            stop_loss=self._decimal(payload.get("stop_loss")),
            take_profit=self._decimal(payload.get("take_profit")),
            pattern=pattern,
            confidence=confidence,
            ai_explanation=explanation,
            execution_latency_ms=float(payload.get("latency_ms") or 0),
            chart_before=tuple(item.path for item in charts if item.phase is ChartPhase.BEFORE),
            chart_during=tuple(item.path for item in charts if item.phase is ChartPhase.DURING),
        )
        self._records[trade_id] = self.learning.store(record)
        if position_id:
            self._position_trades[position_id] = trade_id

    async def _close_from_event(self, event):
        position_id = str(event.payload.get("position_id") or "")
        trade_id = self._position_trades.get(position_id, position_id)
        await self._finalize_trade(trade_id, event.occurred_at)

    async def capture_open_positions(self):
        positions = await self.broker.positions(self.profile.account_id)
        for position in positions:
            comment = str(position.get("comment") or "")
            if not self._owned_broker_position(comment):
                continue
            position_id = str(position.get("ticket") or position.get("identifier") or "")
            trade_id = self._position_trades.get(position_id, position_id)
            await self._capture_trade(
                trade_id,
                comment,
                self._canonical_symbol(str(position.get("symbol") or "")),
                ChartPhase.DURING,
            )

    async def reconcile_closed_positions(self):
        if not self._position_trades:
            return
        open_ids = {
            str(item.get("ticket") or item.get("identifier") or "")
            for item in await self.broker.positions(self.profile.account_id)
        }
        for position_id, trade_id in tuple(self._position_trades.items()):
            if position_id not in open_ids:
                await self._finalize_trade(trade_id, datetime.now(UTC), position_id)

    async def _finalize_trade(self, trade_id, closed_at, position_id=None):
        record = self._records.get(trade_id) or self.learning.get(trade_id, self.profile.account_id)
        if record is None or record.closed_at is not None:
            return
        exit_price = None
        profit = Decimal(0)
        now = datetime.now(UTC)
        history_start = record.opened_at - timedelta(minutes=1)
        if history_start > now:
            history_start = now - timedelta(days=1)
        deals = await self.broker.history_deals(history_start)
        matching = [
            deal
            for deal in deals
            if str(deal.get("position_id") or "") in {str(position_id or ""), trade_id}
            and int(deal.get("entry") or 0) != 0
        ]
        if matching:
            deal = max(matching, key=lambda item: item.get("time_msc") or item.get("time") or 0)
            exit_price = self._decimal(deal.get("price"))
            profit = self._decimal(deal.get("profit")) or Decimal(0)
            timestamp = deal.get("time")
            if timestamp:
                closed_at = datetime.fromtimestamp(int(timestamp), UTC)
        after = await self._capture_trade(
            trade_id, record.strategy, record.symbol, ChartPhase.AFTER
        )
        completed = record.model_copy(
            update={
                "closed_at": closed_at,
                "exit": exit_price,
                "profit": profit,
                "outcome": "win" if profit > 0 else "loss" if profit < 0 else "closed",
                "chart_after": tuple(item.path for item in after),
            }
        )
        self._records[trade_id] = self.learning.store(completed)
        lifecycle = self.learning.knowledge.list_knowledge("position_lifecycle", record.account_id)
        self.replay.build(completed, lifecycle)
        if position_id:
            self._position_trades.pop(position_id, None)

    async def daily_cycle(self):
        reports = self.reports.generate_all(self.profile.account_id)
        self.improvement.analyze_day(self.profile.account_id)
        daily = next((report for report in reports if report.period == "daily"), None)
        if daily is not None and self.events is not None:
            await self.events.publish(
                DomainEvent(
                    event_id=new_correlation_id(),
                    event_type="report.daily.generated",
                    occurred_at=datetime.now(UTC),
                    correlation_id=new_correlation_id(),
                    account_id=self.profile.account_id,
                    payload={
                        "period": daily.period,
                        "trades": daily.trades,
                        "net_profit": str(daily.net_profit),
                        "win_rate": daily.win_rate,
                    },
                )
            )

    async def recover_open_positions(self):
        positions = await self.broker.positions(self.profile.account_id)
        for record in self.memory.search(
            MemoryQuery(account_id=self.profile.account_id, outcome="open", limit=100_000)
        ):
            self._records[record.trade_id] = record
            self._position_trades[record.trade_id] = record.trade_id
        recovered = 0
        open_ids = set()
        for position in positions:
            comment = str(position.get("comment") or "")
            if not self._owned_broker_position(comment):
                continue
            position_id = str(position.get("ticket") or position.get("identifier") or "")
            if not position_id:
                continue
            open_ids.add(position_id)
            record = self.learning.get(position_id, self.profile.account_id)
            if record is None:
                opened_at = datetime.now(UTC)
                if position.get("time"):
                    opened_at = datetime.fromtimestamp(int(position["time"]), UTC)
                record = TradeIntelligenceRecord(
                    trade_id=position_id,
                    account_id=self.profile.account_id,
                    symbol=self._canonical_symbol(str(position.get("symbol") or "unknown")),
                    broker=self.broker_name,
                    strategy=comment or "recovered_aurex",
                    timeframe=Timeframe.M5,
                    opened_at=opened_at,
                    entry=self._decimal(position.get("price_open")) or Decimal("0.00000001"),
                    volume=self._decimal(position.get("volume")) or Decimal(0),
                    direction="buy" if int(position.get("type") or 0) == 0 else "sell",
                    stop_loss=self._decimal(position.get("sl")),
                    take_profit=self._decimal(position.get("tp")),
                    pattern=PatternKind.RANGE,
                    outcome="open",
                )
                self.learning.store(record)
            self._records[position_id] = record
            self._position_trades[position_id] = position_id
            recovered += 1
        for position_id, trade_id in tuple(self._position_trades.items()):
            if position_id not in open_ids:
                await self._finalize_trade(trade_id, datetime.now(UTC), position_id)
        self.logger.info("AIC recovered %d open AUREX position(s)", recovered)

    @staticmethod
    def _owned_broker_position(comment: str) -> bool:
        """Recognize only positions submitted by the Python execution adapter."""
        return comment.strip().upper().startswith("AUREX-")

    def status(self):
        return {
            "Status": "Ready",
            "Tracked Trades": len(self._records),
            "Open Tracked Positions": len(self._position_trades),
            "Background Tasks": len(self._tasks),
            "Storage": str(self.storage.root),
            "Vision": "OpenCV / NumPy / Pillow",
        }

    def memory_status(self):
        records = self.memory.search(MemoryQuery(account_id=self.profile.account_id, limit=5))
        return {
            "Stored Trades": len(
                self.memory.search(MemoryQuery(account_id=self.profile.account_id, limit=100_000))
            ),
            "Latest": "\n".join(
                f"{item.symbol} | {item.outcome} | {item.pattern.value} | {item.profit}"
                for item in records
            ) or "No learned trades yet",
        }

    def pattern_status(self):
        rows = self.patterns.statistics(self.profile.account_id)
        return {
            "Patterns": len(rows),
            "Ranking": "\n".join(
                f"{item.pattern.value.replace('_', ' ').title()} | {item.win_rate:.0%} | {item.net_profit}"
                for item in sorted(rows, key=lambda value: value.net_profit, reverse=True)[:8]
            ) or "No pattern statistics yet",
        }

    def replay_status(self):
        records = tuple(self._records.values())
        return {
            "Replayable Trades": len(records),
            "Latest Trade": max(records, key=lambda item: item.opened_at).trade_id if records else "None",
            "Storage": str(self.storage.root / "replays"),
        }

    async def analyze_market(self, symbol: str, timeframe: Timeframe):
        """Run an operator-requested analysis through existing AIC engines."""
        artifact = await self.capture.capture(
            trade_id=f"manual-{datetime.now(UTC):%Y%m%d%H%M%S}",
            account_id=self.profile.account_id,
            broker=self.broker_name,
            strategy="operator_analysis",
            symbol=symbol,
            timeframe=timeframe,
            phase=ChartPhase.MANUAL,
        )
        vision = self.vision.analyze(artifact)
        structure_provider = getattr(self.capture, "structure_provider", None)
        structure = structure_provider(symbol, timeframe) if structure_provider else None
        analysis = self.institutional.analyze(
            trade_id=artifact.trade_id,
            account_id=self.profile.account_id,
            vision=vision,
            structure=structure,
        )
        return analysis, vision, artifact

    def _canonical_symbol(self, broker_symbol):
        for canonical, configuration in self.profile.symbol_configuration.items():
            if configuration.get("broker_symbol") == broker_symbol:
                return canonical
        return broker_symbol

    @staticmethod
    def _decimal(value):
        try:
            return Decimal(str(value)) if value not in (None, "") else None
        except (InvalidOperation, TypeError, ValueError):
            return None

    @staticmethod
    def _timeframe(value):
        text = str(value or "M5").split(".")[-1]
        try:
            return Timeframe(text)
        except ValueError:
            return Timeframe.M5


async def build_aic_runtime(root: Path, container, profile, logger) -> AICRuntime:
    storage = AICStorage(root / "data" / "aic", logger)
    storage.initialize()
    mapping = {
        symbol: profile.symbol_configuration.get(symbol, {}).get("broker_symbol", symbol)
        for symbol in profile.enabled_symbols
    }
    market_data = MT5MarketDataAdapter(container.mt5_gateway, mapping)
    capture = ChartCaptureEngine(
        storage,
        market_data.historical_candles,
        container.knowledge,
        container.metrics,
        logger,
    )
    capture.structure_provider = container.structure.state
    vision = VisionEngine(storage, container.knowledge, container.metrics, logger)
    confidence = AICConfidenceEngine(container.metrics, logger)
    institutional = InstitutionalAnalysisEngine(
        confidence, container.knowledge, container.metrics, logger
    )
    patterns = PatternDatabase(container.knowledge, container.metrics, logger)
    learning = TradeLearningEngine(
        container.knowledge, storage, patterns, container.metrics, logger
    )
    memory = IntelligenceMemoryEngine(container.knowledge, storage.root)
    replay = TradeReplayEngine(storage, container.knowledge, container.metrics, logger)
    reports = IntelligenceReportEngine(
        memory, storage, container.knowledge, container.metrics, logger
    )
    improvement = SelfImprovementEngine(
        memory, storage, container.knowledge, container.metrics, logger
    )
    report = await container.broker.inspect_capabilities()
    runtime = AICRuntime(
        storage,
        capture,
        vision,
        institutional,
        patterns,
        learning,
        memory,
        replay,
        reports,
        improvement,
        container.broker,
        profile,
        report.broker_name,
        logger,
    )
    runtime.subscribe(container.events)
    await runtime.recover_open_positions()
    await runtime.register_jobs(container.scheduler)
    logger.info("AUREX Intelligence Core composed successfully")
    return runtime
