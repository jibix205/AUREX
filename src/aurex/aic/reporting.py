"""Daily through yearly AIC reports over permanent trade memory."""

import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import ClassVar

from aurex.aic.memory import IntelligenceMemoryEngine, MemoryQuery
from aurex.aic.models import PatternKind, PeriodReport, TradeIntelligenceRecord
from aurex.aic.storage import AICStorage


class IntelligenceReportEngine:
    WINDOWS: ClassVar[dict[str, timedelta]] = {
        "daily": timedelta(days=1),
        "weekly": timedelta(days=7),
        "monthly": timedelta(days=31),
        "quarterly": timedelta(days=92),
        "yearly": timedelta(days=366),
    }

    def __init__(self, memory: IntelligenceMemoryEngine, storage: AICStorage, knowledge=None, metrics=None, logger=None):
        self.memory = memory
        self.storage = storage
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.reporting")

    def generate(self, period: str, account_id: str | None = None, now: datetime | None = None) -> PeriodReport:
        if period not in self.WINDOWS:
            raise ValueError(f"Unsupported report period: {period}")
        ended = now or datetime.now(UTC)
        started = ended - self.WINDOWS[period]
        records = tuple(
            record
            for record in self.memory.search(MemoryQuery(account_id=account_id, limit=100_000))
            if record.closed_at is not None and started <= record.closed_at <= ended
        )
        report = self._build(period, started, ended, records)
        identity = f"{period}_{ended.strftime('%Y%m%dT%H%M%SZ')}"
        self.storage.write_json("reports", identity, report.model_dump(mode="json"))
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_report",
                identity,
                report.model_dump(mode="json"),
                ended,
                account_id,
                identity,
            )
        if self.metrics is not None:
            self.metrics.increment(f"aic.report.{period}")
        self.logger.info("AIC %s report generated with %d trades", period, len(records))
        return report

    def generate_all(self, account_id: str | None = None, now: datetime | None = None):
        return tuple(self.generate(period, account_id, now) for period in self.WINDOWS)

    @classmethod
    def _build(cls, period, started, ended, records: tuple[TradeIntelligenceRecord, ...]):
        profits = [record.profit for record in records]
        wins = [value for value in profits if value > 0]
        losses = [value for value in profits if value < 0]
        equity = peak = maximum_drawdown = Decimal(0)
        for profit in profits:
            equity += profit
            peak = max(peak, equity)
            maximum_drawdown = max(maximum_drawdown, peak - equity)
        by_strategy = cls._profit_groups(records, "strategy")
        by_session = cls._profit_groups(records, "session")
        by_pattern = cls._profit_groups(records, "pattern")
        return PeriodReport(
            period=period,
            started_at=started,
            ended_at=ended,
            trades=len(records),
            wins=len(wins),
            losses=len(losses),
            net_profit=sum(profits, Decimal(0)),
            win_rate=len(wins) / len(records) if records else 0,
            maximum_drawdown=maximum_drawdown,
            best_strategy=cls._rank(by_strategy, True),
            worst_strategy=cls._rank(by_strategy, False),
            best_session=cls._rank(by_session, True),
            worst_session=cls._rank(by_session, False),
            most_profitable_pattern=cls._pattern(cls._rank(by_pattern, True)),
            least_profitable_pattern=cls._pattern(cls._rank(by_pattern, False)),
        )

    @staticmethod
    def _profit_groups(records, attribute):
        groups = defaultdict(lambda: Decimal(0))
        for record in records:
            value = getattr(record, attribute)
            key = value.value if isinstance(value, PatternKind) else str(value)
            groups[key] += record.profit
        return dict(groups)

    @staticmethod
    def _rank(values, best):
        if not values:
            return None
        selector = max if best else min
        return selector(values, key=values.get)

    @staticmethod
    def _pattern(value):
        try:
            return PatternKind(value) if value else None
        except ValueError:
            return None
