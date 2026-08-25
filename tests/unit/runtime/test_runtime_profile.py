from pathlib import Path
import pytest

from aurex.runtime.profile import load_runtime_profile

_PROFILE_PATH = Path("config/runtime_profile.json")


@pytest.mark.skipif(
    not _PROFILE_PATH.exists(),
    reason="config/runtime_profile.json not present in this environment",
)
def test_default_runtime_profile_is_valid_production_account_configuration() -> None:
    profile = load_runtime_profile(_PROFILE_PATH)
    assert profile.runtime_mode == "live"
    assert profile.account_id == "161697028"
    assert profile.server == "Exness-MT5Real21"
    assert profile.enabled_symbols
    assert profile.enabled_timeframes
    assert "ema_pullback_scalper" in profile.enabled_strategy_plugins
    assert profile.strategy_loss_limit == 3
    assert profile.strategy_pause_minutes == 30
