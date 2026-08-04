"""Unified 0-100 AIC confidence scoring built from existing normalized evidence."""

import logging
from typing import ClassVar

from aurex.aic.models import ConfidenceBreakdown, VisionAnalysis


class AICConfidenceEngine:
    WEIGHTS: ClassVar[dict[str, float]] = {
        "market_structure": 0.15,
        "ema_alignment": 0.10,
        "liquidity": 0.10,
        "fvg": 0.07,
        "order_block": 0.08,
        "volume": 0.06,
        "atr": 0.08,
        "trend": 0.10,
        "spread": 0.08,
        "risk": 0.08,
        "historical_win_rate": 0.06,
        "news": 0.04,
    }

    def __init__(self, metrics=None, logger=None) -> None:
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.confidence")

    def calculate(
        self,
        *,
        vision: VisionAnalysis,
        structure_score: float = 0.5,
        volume_score: float = 0.5,
        atr_score: float = 0.5,
        spread_score: float = 0.5,
        risk_score: float = 0.5,
        historical_win_rate: float = 0.5,
        news_allowed: bool = True,
    ) -> ConfidenceBreakdown:
        values = {
            "market_structure": structure_score,
            "ema_alignment": vision.score("ema", 0.5),
            "liquidity": vision.score("liquidity", 0.5),
            "fvg": vision.score("fvg", 0.35),
            "order_block": vision.score("order_block", 0.35),
            "volume": volume_score,
            "atr": atr_score,
            "trend": vision.score("trend", 0.5),
            "spread": spread_score,
            "risk": risk_score,
            "historical_win_rate": historical_win_rate,
            "news": 1.0 if news_allowed else 0.0,
        }
        normalized = {key: max(0.0, min(1.0, float(value))) for key, value in values.items()}
        total = round(sum(normalized[key] * weight for key, weight in self.WEIGHTS.items()) * 100, 2)
        explanation = tuple(
            f"{key.replace('_', ' ').title()}: {normalized[key] * 100:.0f}%"
            for key in sorted(normalized, key=lambda item: self.WEIGHTS[item], reverse=True)
        )
        if self.metrics is not None:
            self.metrics.increment("aic.confidence.calculated")
            self.metrics.gauge("aic.confidence.score", total)
        self.logger.info("AIC confidence calculated: %.2f", total)
        return ConfidenceBreakdown(
            total=total,
            components={key: round(value * 100, 2) for key, value in normalized.items()},
            explanation=explanation,
        )
