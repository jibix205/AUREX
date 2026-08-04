"""Fusion of existing AUREX structure/risk context with chart vision."""

import logging
from datetime import UTC, datetime
from decimal import Decimal

from aurex.aic.confidence import AICConfidenceEngine
from aurex.aic.models import InstitutionalAnalysis, VisionAnalysis
from aurex.core.utilities.identifiers import new_correlation_id


class InstitutionalAnalysisEngine:
    def __init__(self, confidence: AICConfidenceEngine, knowledge=None, metrics=None, logger=None) -> None:
        self.confidence = confidence
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.institutional")

    def analyze(
        self,
        *,
        trade_id: str,
        account_id: str,
        vision: VisionAnalysis,
        structure=None,
        entry: Decimal | None = None,
        stop_loss: Decimal | None = None,
        take_profit: Decimal | None = None,
        risk_suitability: float = 0.5,
        spread_score: float = 0.5,
        historical_win_rate: float = 0.5,
        news_allowed: bool = True,
    ) -> InstitutionalAnalysis:
        structure_score = float(getattr(structure, "confidence", 0.5))
        breakdown = self.confidence.calculate(
            vision=vision,
            structure_score=structure_score,
            spread_score=spread_score,
            risk_score=risk_suitability,
            historical_win_rate=historical_win_rate,
            news_allowed=news_allowed,
        )
        trend = str(getattr(structure, "trend", vision.trend)).split(".")[-1]
        structures = tuple(
            item.name
            for item in vision.detections
            if item.confidence >= 0.55
            and item.name in {"bos", "choch", "fvg", "liquidity", "order_block", "breaker_block", "mitigation_block"}
        )
        liquidity = tuple(
            Decimal(str(item.price))
            for item in getattr(structure, "liquidity", ())
            if getattr(item, "price", None) is not None
        )
        zone = None
        if entry is not None and stop_loss is not None:
            zone = (min(entry, stop_loss), max(entry, stop_loss))
        execution_score = min(100.0, breakdown.total * 0.7 + spread_score * 15 + risk_suitability * 15)
        analysis = InstitutionalAnalysis(
            analysis_id=new_correlation_id(),
            trade_id=trade_id,
            analyzed_at=datetime.now(UTC),
            market_bias=trend,
            trend_strength=round(vision.score("trend") * 100, 2),
            institutional_structure=structures,
            entry_zone=zone,
            invalidation=stop_loss,
            liquidity_map=liquidity,
            risk_score=round((1 - risk_suitability) * 100, 2),
            confidence_score=breakdown.total,
            execution_score=round(execution_score, 2),
            explanation=breakdown.explanation,
        )
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge(
                "aic_analysis",
                analysis.analysis_id,
                analysis.model_dump(mode="json"),
                analysis.analyzed_at,
                account_id,
                analysis.analysis_id,
            )
        if self.metrics is not None:
            self.metrics.increment("aic.institutional.analysis")
        self.logger.info("AIC institutional analysis completed for %s", trade_id)
        return analysis
