from pathlib import Path

from aurex.runtime.profile import load_runtime_profile


def test_default_runtime_profile_is_valid_real_account_configuration() -> None:
    profile = load_runtime_profile(Path("config/runtime_profile.json"))
    assert profile.runtime_mode in {"paper", "live"}
    assert profile.account_id == "17240147"
    assert profile.server == "Headway-Real"
    assert profile.enabled_symbols
    assert profile.enabled_timeframes
    assert "ema_pullback_scalper" in profile.enabled_strategy_plugins
    assert profile.strategy_loss_limit == 3
    assert profile.strategy_pause_minutes == 30
