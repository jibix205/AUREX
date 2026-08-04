"""Permanent normalized trade-intelligence journal."""

import logging

from aurex.aic.models import TradeIntelligenceRecord
from aurex.aic.patterns import PatternDatabase
from aurex.aic.storage import AICStorage


class TradeLearningEngine:
    def __init__(self, knowledge, storage: AICStorage, patterns: PatternDatabase, metrics=None, logger=None) -> None:
        self.knowledge = knowledge
        self.storage = storage
        self.patterns = patterns
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.learning")

    def store(self, record: TradeIntelligenceRecord) -> TradeIntelligenceRecord:
        self.knowledge.upsert_knowledge(
            "aic_trade",
            record.trade_id,
            record.model_dump(mode="json"),
            record.closed_at or record.opened_at,
            record.account_id,
            record.trade_id,
        )
        self.storage.write_json("memory", record.trade_id, record.model_dump(mode="json"))
        self.patterns.record(record)
        if self.metrics is not None:
            self.metrics.increment("aic.learning.trade_stored")
        self.logger.info("AIC learning record stored: %s", record.trade_id)
        return record

    def get(self, trade_id: str, account_id: str | None = None) -> TradeIntelligenceRecord | None:
        payload = self.knowledge.get_knowledge("aic_trade", trade_id, account_id)
        return TradeIntelligenceRecord.model_validate(payload) if payload else None
