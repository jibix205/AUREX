from datetime import UTC, datetime
from decimal import Decimal

from aurex.aic.confidence import AICConfidenceEngine
from aurex.aic.institutional import InstitutionalAnalysisEngine
from aurex.aic.models import VisionAnalysis, VisionDetection


def vision():
    return VisionAnalysis(
        analysis_id="analysis",
        chart_id="chart",
        analyzed_at=datetime.now(UTC),
        candle_count=100,
        trend="bullish",
        volatility=0.6,
        detections=tuple(
            VisionDetection(name=name, confidence=score, direction="bullish")
            for name, score in (
                ("trend", 0.9),
                ("ema", 0.8),
                ("liquidity", 0.7),
                ("fvg", 0.65),
                ("order_block", 0.75),
                ("bos", 0.85),
            )
        ),
    )


def test_confidence_is_explainable_zero_to_one_hundred():
    result = AICConfidenceEngine().calculate(
        vision=vision(),
        structure_score=0.8,
        volume_score=0.7,
        atr_score=0.8,
        spread_score=0.9,
        risk_score=0.9,
        historical_win_rate=0.65,
    )
    assert 0 <= result.total <= 100
    assert set(result.components) == set(AICConfidenceEngine.WEIGHTS)
    assert len(result.explanation) == len(result.components)


def test_institutional_analysis_fuses_existing_context(knowledge):
    engine = InstitutionalAnalysisEngine(AICConfidenceEngine(), knowledge)
    result = engine.analyze(
        trade_id="trade-1",
        account_id="account",
        vision=vision(),
        entry=Decimal(2000),
        stop_loss=Decimal(1995),
        take_profit=Decimal(2010),
        risk_suitability=0.9,
    )
    assert result.market_bias == "bullish"
    assert "bos" in result.institutional_structure
    assert result.entry_zone == (Decimal(1995), Decimal(2000))
    assert result.execution_score > 0
