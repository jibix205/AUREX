"""Immutable read-only reporting DTOs."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class JournalRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_id: str
    symbol: str
    strategy_id: str
    execution_mode: str
    opened_at: datetime
    closed_at: datetime | None
    entry: Decimal
    exit: Decimal | None
    volume: Decimal
    profit: Decimal
    reward_risk: Decimal
    outcome: str
    timeframe: str
    session: str


class PaperPerformanceReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    trades: int
    wins: int
    losses: int
    net_profit: Decimal
    win_rate: float
    average_reward_risk: float


class PeriodReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    period_name: str
    started_at: datetime
    ended_at: datetime
    performance: PaperPerformanceReport


class StrategyComparisonReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    performance_by_strategy: dict[str, PaperPerformanceReport]


class SymbolComparisonReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    performance_by_symbol: dict[str, PaperPerformanceReport]


class DrawdownReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    maximum_drawdown: Decimal
    equity_curve: tuple[Decimal, ...]


class ReportBundle(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_journal: tuple[JournalRecord, ...]
    risk_journal: tuple[dict[str, object], ...] = ()
    strategy_journal: tuple[dict[str, object], ...] = ()
    paper_performance: PaperPerformanceReport
    daily_report: PeriodReport | None = None
    weekly_report: PeriodReport | None = None
    monthly_report: PeriodReport | None = None
    strategy_comparison: StrategyComparisonReport
    symbol_comparison: SymbolComparisonReport
    drawdown_report: DrawdownReport
    news_impact_report: tuple[dict[str, object], ...] = ()
    adaptive_performance_report: dict[str, object] = {}
