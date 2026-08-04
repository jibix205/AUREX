"""Evidence-only daily review; recommendations never alter trading policy automatically."""

import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aurex.aic.memory import IntelligenceMemoryEngine, MemoryQuery
from aurex.aic.models import ImprovementRecommendation
from aurex.aic.storage import AICStorage


class SelfImprovementEngine:
    def __init__(self, memory: IntelligenceMemoryEngine, storage: AICStorage, knowledge=None, metrics=None, logger=None):
        self.memory = memory
        self.storage = storage
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.self_improvement")

    def analyze_day(self, account_id: str | None = None, now: datetime | None = None) -> ImprovementRecommendation:
        current = now or datetime.now(UTC)
        start = current - timedelta(days=1)
        records = tuple(
            record
            for record in self.memory.search(MemoryQuery(account_id=account_id, limit=100_000))
            if record.closed_at is not None and start <= record.closed_at <= current
        )
        winners = [record for record in records if record.profit > 0]
        losers = [record for record in records if record.profit < 0]
        best = max(records, key=lambda item: item.profit, default=None)
        worst = min(records, key=lambda item: item.profit, default=None)
        mistakes = []
        recommendations = []
        low_confidence_losses = [item for item in losers if item.confidence < 60]
        negative_rr = [item for item in losers if item.reward_risk < Decimal(1)]
        if low_confidence_losses:
            mistakes.append(f"{len(low_confidence_losses)} losing trades had confidence below 60.")
            recommendations.append("Require stronger confluence before repeating low-confidence setups.")
        if negative_rr:
            mistakes.append(f"{len(negative_rr)} losing trades had planned reward/risk below 1.")
            recommendations.append("Review invalidation and target placement for sub-1R setups.")
        if losers and not recommendations:
            recommendations.append("Review losing replay timelines for repeated structure or timing errors.")
        if winners:
            recommendations.append("Preserve the conditions shared by today's winning setups.")
        result = ImprovementRecommendation(
            generated_at=current,
            summary=f"{len(records)} trades reviewed: {len(winners)} winners, {len(losers)} losers.",
            winners=len(winners),
            losers=len(losers),
            best_setup=f"{best.strategy} / {best.pattern.value}" if best else None,
            worst_setup=f"{worst.strategy} / {worst.pattern.value}" if worst else None,
            mistakes=tuple(mistakes),
            recommendations=tuple(recommendations),
        )
        identity = current.strftime("%Y-%m-%d")
        self.storage.write_json("analysis", f"daily_review_{identity}", result.model_dump(mode="json"))
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_improvement",
                identity,
                result.model_dump(mode="json"),
                current,
                account_id,
                identity,
            )
        if self.metrics is not None:
            self.metrics.increment("aic.self_improvement.review")
        self.logger.info("AIC daily self-improvement review completed: %s", result.summary)
        return result
