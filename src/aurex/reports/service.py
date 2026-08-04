"""Read-only reports built from persisted public records."""
from collections.abc import Iterable
from datetime import datetime, timedelta
from decimal import Decimal

from aurex.reports.models import (
    DrawdownReport,
    JournalRecord,
    PaperPerformanceReport,
    PeriodReport,
    ReportBundle,
    StrategyComparisonReport,
    SymbolComparisonReport,
)
from aurex.strategy_performance import TradeOutcome
from aurex.strategy_performance.storage import StrategyPerformanceStorage


class ReportingService:
    """Builds journals and reports from immutable stored trade outcomes."""

    def __init__(self, performance_storage: StrategyPerformanceStorage, knowledge=None) -> None:
        self.performance_storage = performance_storage
        self.knowledge = knowledge

    def bundle(self, now: datetime | None = None) -> ReportBundle:
        outcomes = tuple(self.performance_storage.load_trade_outcomes())
        journal = tuple(self._journal_record(outcome) for outcome in outcomes)
        paper = self._performance(outcomes)
        current = now or max((row.closed_at or row.opened_at for row in journal), default=None)
        risk_journal = self._knowledge("risk_decision")
        strategy_journal = self._knowledge("strategy_orchestration") + self._knowledge("event_summary")
        news_impact = self._knowledge("news_impact") + self._knowledge("news_snapshot")
        return ReportBundle(
            trade_journal=journal,
            risk_journal=tuple(risk_journal),
            strategy_journal=tuple(x for x in strategy_journal if "strategy" in str(x).lower()),
            paper_performance=paper,
            daily_report=self._period("daily", outcomes, current, timedelta(days=1)),
            weekly_report=self._period("weekly", outcomes, current, timedelta(days=7)),
            monthly_report=self._period("monthly", outcomes, current, timedelta(days=31)),
            strategy_comparison=StrategyComparisonReport(
                performance_by_strategy={
                    key: self._performance(items)
                    for key, items in self._group(outcomes, lambda item: item.trade.strategy_id).items()
                }
            ),
            symbol_comparison=SymbolComparisonReport(
                performance_by_symbol={
                    key: self._performance(items)
                    for key, items in self._group(outcomes, lambda item: item.trade.symbol).items()
                }
            ),
            drawdown_report=self._drawdown(outcomes),
            news_impact_report=tuple(news_impact),
            adaptive_performance_report={
                "strategies": tuple(sorted({outcome.trade.strategy_id for outcome in outcomes})),
            },
        )

    @staticmethod
    def _journal_record(outcome: TradeOutcome) -> JournalRecord:
        trade = outcome.trade
        return JournalRecord(
            trade_id=trade.trade_id,
            symbol=trade.symbol,
            strategy_id=trade.strategy_id,
            execution_mode=outcome.execution_mode,
            opened_at=trade.opened_at,
            closed_at=trade.closed_at,
            entry=trade.entry,
            exit=trade.exit,
            volume=trade.volume,
            profit=trade.profit or Decimal("0"),
            reward_risk=trade.rr or Decimal("0"),
            outcome=trade.outcome,
            timeframe=outcome.timeframe,
            session=outcome.session,
        )

    @classmethod
    def _period(
        cls,
        name: str,
        outcomes: tuple[TradeOutcome, ...],
        now: datetime | None,
        window: timedelta,
    ) -> PeriodReport | None:
        if now is None:
            return None
        start = now - window
        selected = tuple(
            outcome
            for outcome in outcomes
            if outcome.trade.closed_at is not None and start <= outcome.trade.closed_at <= now
        )
        return PeriodReport(period_name=name, started_at=start, ended_at=now, performance=cls._performance(selected))

    @staticmethod
    def _group(outcomes: tuple[TradeOutcome, ...], key):
        grouped: dict[str, list[TradeOutcome]] = {}
        for outcome in outcomes:
            grouped.setdefault(key(outcome), []).append(outcome)
        return grouped

    @staticmethod
    def _performance(outcomes: Iterable[TradeOutcome]) -> PaperPerformanceReport:
        items = tuple(outcomes)
        profits = tuple(item.trade.profit or Decimal("0") for item in items)
        wins = tuple(value for value in profits if value > 0)
        losses = tuple(value for value in profits if value < 0)
        reward_risk = tuple(item.trade.rr or Decimal("0") for item in items)
        return PaperPerformanceReport(
            trades=len(items),
            wins=len(wins),
            losses=len(losses),
            net_profit=sum(profits, Decimal("0")),
            win_rate=(len(wins) / len(items)) if items else 0,
            average_reward_risk=float(sum(reward_risk, Decimal("0")) / len(items)) if items else 0,
        )

    @staticmethod
    def _drawdown(outcomes: tuple[TradeOutcome, ...]) -> DrawdownReport:
        equity = Decimal("0")
        peak = Decimal("0")
        drawdown = Decimal("0")
        curve = []
        for outcome in sorted(outcomes, key=lambda item: item.trade.closed_at or item.trade.opened_at):
            equity += outcome.trade.profit or Decimal("0")
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
            curve.append(equity)
        return DrawdownReport(maximum_drawdown=drawdown, equity_curve=tuple(curve))

    def _knowledge(self, category: str) -> tuple[dict[str, object], ...]:
        if self.knowledge is None or not hasattr(self.knowledge, "list_knowledge"):
            return ()
        return tuple(self.knowledge.list_knowledge(category))
