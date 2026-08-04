"""Persistent trade-pattern classification and statistics."""

import logging
from collections import defaultdict
from decimal import Decimal

from aurex.aic.models import PatternKind, PatternStatistics, TradeIntelligenceRecord, VisionAnalysis


class PatternDatabase:
    def __init__(self, knowledge, metrics=None, logger=None) -> None:
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.patterns")

    def classify(self, vision: VisionAnalysis, timeframe: str = "M5") -> PatternKind:
        scores = {
            PatternKind.LIQUIDITY_SWEEP: vision.score("liquidity"),
            PatternKind.BREAKOUT: vision.score("bos"),
            PatternKind.FAKEOUT: min(vision.score("bos"), vision.score("choch")),
            PatternKind.COMPRESSION: vision.score("compression"),
            PatternKind.EXPANSION: vision.score("expansion"),
            PatternKind.RANGE: vision.score("range"),
            PatternKind.ORDER_BLOCK_ENTRY: vision.score("order_block"),
            PatternKind.FVG_ENTRY: vision.score("fvg"),
            PatternKind.TREND_REVERSAL: vision.score("choch"),
            PatternKind.TREND_CONTINUATION: vision.score("trend"),
            PatternKind.INSTITUTIONAL_PULLBACK: (
                vision.score("order_block") + vision.score("mitigation_block")
            ) / 2,
            PatternKind.SCALP: 0.58 if timeframe in {"M1", "M5"} else 0.2,
            PatternKind.SWING: 0.58 if timeframe in {"H1", "H4", "D1"} else 0.2,
        }
        return max(scores, key=scores.get)

    def record(self, record: TradeIntelligenceRecord) -> None:
        self.knowledge.upsert_knowledge(
            "aic_pattern_trade",
            record.trade_id,
            record.model_dump(mode="json"),
            record.closed_at or record.opened_at,
            record.account_id,
            record.trade_id,
        )
        if self.metrics is not None:
            self.metrics.increment(f"aic.pattern.{record.pattern.value}")
        self.logger.info("AIC pattern recorded: %s -> %s", record.trade_id, record.pattern)

    def statistics(self, account_id: str | None = None) -> tuple[PatternStatistics, ...]:
        grouped = defaultdict(list)
        for payload in self.knowledge.list_knowledge("aic_pattern_trade", account_id):
            record = TradeIntelligenceRecord.model_validate(payload)
            if record.closed_at is not None:
                grouped[record.pattern].append(record)
        results = []
        for pattern, records in sorted(grouped.items(), key=lambda item: item[0].value):
            wins = [item for item in records if item.profit > 0]
            losses = [item for item in records if item.profit < 0]
            results.append(
                PatternStatistics(
                    pattern=pattern,
                    trades=len(records),
                    wins=len(wins),
                    losses=len(losses),
                    win_rate=len(wins) / len(records) if records else 0,
                    net_profit=sum((item.profit for item in records), Decimal(0)),
                    average_reward_risk=sum((item.reward_risk for item in records), Decimal(0))
                    / Decimal(len(records)),
                )
            )
        return tuple(results)
