"""Searchable AIC memory over existing Knowledge Base records."""

from dataclasses import dataclass
from pathlib import Path

from aurex.aic.models import PatternKind, TradeIntelligenceRecord


@dataclass(frozen=True)
class MemoryQuery:
    account_id: str | None = None
    symbol: str | None = None
    outcome: str | None = None
    session: str | None = None
    strategy: str | None = None
    pattern: PatternKind | None = None
    minimum_confidence: float | None = None
    maximum_confidence: float | None = None
    limit: int = 100


class IntelligenceMemoryEngine:
    def __init__(self, knowledge, storage_root: Path) -> None:
        self.knowledge = knowledge
        self.storage_root = storage_root

    def search(self, query: MemoryQuery) -> tuple[TradeIntelligenceRecord, ...]:
        records = (
            TradeIntelligenceRecord.model_validate(payload)
            for payload in self.knowledge.list_knowledge("aic_trade", query.account_id)
        )
        filtered = [
            record
            for record in records
            if (query.symbol is None or record.symbol.upper() == query.symbol.upper())
            and (query.outcome is None or record.outcome.lower() == query.outcome.lower())
            and (query.session is None or record.session.lower() == query.session.lower())
            and (query.strategy is None or record.strategy.lower() == query.strategy.lower())
            and (query.pattern is None or record.pattern is query.pattern)
            and (query.minimum_confidence is None or record.confidence >= query.minimum_confidence)
            and (query.maximum_confidence is None or record.confidence <= query.maximum_confidence)
        ]
        return tuple(sorted(filtered, key=lambda item: item.opened_at, reverse=True)[: query.limit])

    def screenshots(self, trade_id: str | None = None) -> tuple[Path, ...]:
        root = self.storage_root / "charts"
        if not root.exists():
            return ()
        images = root.rglob("*.png")
        if trade_id is not None:
            images = (path for path in images if trade_id in path.parts)
        return tuple(sorted(images))

    def gold_trades(self, account_id: str | None = None):
        return self.search(MemoryQuery(account_id=account_id, symbol="XAUUSDC"))

    def btc_trades(self, account_id: str | None = None):
        return self.search(MemoryQuery(account_id=account_id, symbol="BTCUSDC"))
