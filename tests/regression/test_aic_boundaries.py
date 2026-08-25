from pathlib import Path

from aurex.aic.runtime import AICRuntime
from aurex.aic.vision import VisionEngine


def test_aic_detector_contract_covers_all_requested_features():
    required = {
        "candles", "trend", "ema", "vwap", "swing_high", "swing_low", "bos", "choch",
        "fvg", "liquidity", "equal_high", "equal_low", "order_block", "breaker_block",
        "mitigation_block", "supply", "demand", "support", "resistance", "trendline",
        "channel", "range", "compression", "expansion", "volatility",
    }
    assert set(VisionEngine.DETECTION_NAMES) == required


def test_aic_has_no_execution_or_risk_authority():
    from aurex.aic import (
        capture,
        confidence,
        institutional,
        learning,
        memory,
        patterns,
        replay,
        reporting,
        vision,
    )

    modules = (capture, confidence, institutional, learning, memory, patterns, replay, reporting, vision)
    forbidden = ("place_order(", "close_position(", "modify_position(", "risk.approved")
    for module in modules:
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert not any(item in source for item in forbidden)


def test_aic_broker_recovery_excludes_unrelated_aurex_named_ea():
    assert AICRuntime._owned_broker_position("AUREX-d0ed212fae")
    assert not AICRuntime._owned_broker_position("AUREX M1 Scalper")
    assert not AICRuntime._owned_broker_position("")
