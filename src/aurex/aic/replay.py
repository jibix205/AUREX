"""Replayable trade timelines assembled from durable AUREX intelligence records."""

import logging
from datetime import UTC, datetime

from aurex.aic.models import ReplayEvent, TradeIntelligenceRecord, TradeReplay
from aurex.aic.storage import AICStorage


class TradeReplayEngine:
    def __init__(self, storage: AICStorage, knowledge=None, metrics=None, logger=None) -> None:
        self.storage = storage
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.replay")

    def build(self, record: TradeIntelligenceRecord, lifecycle=()) -> TradeReplay:
        events = [
            ReplayEvent(
                timestamp=record.opened_at,
                event_type="before_entry",
                title="Before Entry",
                details={"confidence": record.confidence, "pattern": record.pattern.value},
                chart=record.chart_before[0] if record.chart_before else None,
            ),
            ReplayEvent(
                timestamp=record.opened_at,
                event_type="entry",
                title="Entry",
                details={
                    "entry": str(record.entry),
                    "stop_loss": str(record.stop_loss) if record.stop_loss else None,
                    "take_profit": str(record.take_profit) if record.take_profit else None,
                },
                chart=record.chart_during[0] if record.chart_during else None,
            ),
        ]
        for item in lifecycle:
            timestamp = item.get("timestamp") or item.get("updated_at") or record.opened_at
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp)
            events.append(
                ReplayEvent(
                    timestamp=timestamp,
                    event_type=str(item.get("action", "position_update")),
                    title=str(item.get("action", "Position Update")).replace("_", " ").title(),
                    details=dict(item),
                )
            )
        if record.closed_at is not None:
            events.append(
                ReplayEvent(
                    timestamp=record.closed_at,
                    event_type="exit",
                    title="Exit",
                    details={
                        "exit": str(record.exit) if record.exit else None,
                        "profit": str(record.profit),
                        "outcome": record.outcome,
                    },
                    chart=record.chart_after[0] if record.chart_after else None,
                )
            )
        replay = TradeReplay(
            trade_id=record.trade_id,
            generated_at=datetime.now(UTC),
            timeline=tuple(sorted(events, key=lambda event: event.timestamp)),
        )
        self.storage.write_json("replays", record.trade_id, replay.model_dump(mode="json"))
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_replay",
                record.trade_id,
                replay.model_dump(mode="json"),
                replay.generated_at,
                record.account_id,
                record.trade_id,
            )
        if self.metrics is not None:
            self.metrics.increment("aic.replay.generated")
        self.logger.info("AIC replay generated: %s", record.trade_id)
        return replay
