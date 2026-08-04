"""Immutable contracts shared by every AUREX Intelligence Core module."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from aurex.market.models import Timeframe


class ChartPhase(StrEnum):
    BEFORE = "before"
    DURING = "during"
    AFTER = "after"
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class PatternKind(StrEnum):
    TREND_CONTINUATION = "trend_continuation"
    TREND_REVERSAL = "trend_reversal"
    LIQUIDITY_SWEEP = "liquidity_sweep"
    BREAKOUT = "breakout"
    FAKEOUT = "fakeout"
    COMPRESSION = "compression"
    EXPANSION = "expansion"
    RANGE = "range"
    SCALP = "scalp"
    SWING = "swing"
    INSTITUTIONAL_PULLBACK = "institutional_pullback"
    ORDER_BLOCK_ENTRY = "order_block_entry"
    FVG_ENTRY = "fvg_entry"


class ChartArtifact(BaseModel):
    model_config = ConfigDict(frozen=True)

    artifact_id: str
    trade_id: str
    account_id: str
    broker: str
    strategy: str
    symbol: str
    timeframe: Timeframe
    phase: ChartPhase
    captured_at: datetime
    path: Path
    candle_count: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class VisionDetection(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    confidence: float = Field(ge=0, le=1)
    direction: str = "neutral"
    price_zone: tuple[float, float] | None = None
    explanation: str = ""


class VisionAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    analysis_id: str
    chart_id: str
    analyzed_at: datetime
    candle_count: int
    trend: str
    volatility: float = Field(ge=0)
    detections: tuple[VisionDetection, ...]
    annotated_path: Path | None = None

    def score(self, name: str, default: float = 0.0) -> float:
        item = next((item for item in self.detections if item.name == name), None)
        return item.confidence if item else default


class ConfidenceBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    total: float = Field(ge=0, le=100)
    components: dict[str, float]
    explanation: tuple[str, ...]


class InstitutionalAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    analysis_id: str
    trade_id: str
    analyzed_at: datetime
    market_bias: str
    trend_strength: float = Field(ge=0, le=100)
    institutional_structure: tuple[str, ...]
    entry_zone: tuple[Decimal, Decimal] | None = None
    invalidation: Decimal | None = None
    liquidity_map: tuple[Decimal, ...] = ()
    risk_score: float = Field(ge=0, le=100)
    confidence_score: float = Field(ge=0, le=100)
    execution_score: float = Field(ge=0, le=100)
    explanation: tuple[str, ...] = ()


class TradeIntelligenceRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_id: str
    account_id: str
    symbol: str
    broker: str
    strategy: str
    timeframe: Timeframe
    opened_at: datetime
    closed_at: datetime | None = None
    entry: Decimal
    volume: Decimal = Decimal(0)
    direction: str = "unknown"
    exit: Decimal | None = None
    stop_loss: Decimal | None = None
    take_profit: Decimal | None = None
    profit: Decimal = Decimal(0)
    reward_risk: Decimal = Decimal(0)
    spread: Decimal = Decimal(0)
    atr: Decimal = Decimal(0)
    session: str = "unknown"
    pattern: PatternKind = PatternKind.RANGE
    confidence: float = Field(default=0, ge=0, le=100)
    ai_explanation: str = ""
    execution_latency_ms: float = Field(default=0, ge=0)
    chart_before: tuple[Path, ...] = ()
    chart_during: tuple[Path, ...] = ()
    chart_after: tuple[Path, ...] = ()
    outcome: str = "open"


class PatternStatistics(BaseModel):
    model_config = ConfigDict(frozen=True)

    pattern: PatternKind
    trades: int
    wins: int
    losses: int
    win_rate: float = Field(ge=0, le=1)
    net_profit: Decimal
    average_reward_risk: Decimal


class ReplayEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    timestamp: datetime
    event_type: str
    title: str
    details: dict[str, object] = Field(default_factory=dict)
    chart: Path | None = None


class TradeReplay(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_id: str
    generated_at: datetime
    timeline: tuple[ReplayEvent, ...]


class PeriodReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    period: str
    started_at: datetime
    ended_at: datetime
    trades: int
    wins: int
    losses: int
    net_profit: Decimal
    win_rate: float
    maximum_drawdown: Decimal
    best_strategy: str | None = None
    worst_strategy: str | None = None
    best_session: str | None = None
    worst_session: str | None = None
    most_profitable_pattern: PatternKind | None = None
    least_profitable_pattern: PatternKind | None = None


class ImprovementRecommendation(BaseModel):
    model_config = ConfigDict(frozen=True)

    generated_at: datetime
    summary: str
    winners: int
    losers: int
    best_setup: str | None = None
    worst_setup: str | None = None
    mistakes: tuple[str, ...] = ()
    recommendations: tuple[str, ...] = ()
