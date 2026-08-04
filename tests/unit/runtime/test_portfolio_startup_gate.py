from types import SimpleNamespace

from aurex.runtime.app import _position_limit_breached


def test_position_limit_gate_pauses_at_total_symbol_or_asset_limit():
    policy = SimpleNamespace(
        max_positions=10,
        max_positions_per_symbol=2,
        max_positions_per_asset_class=3,
    )
    one = SimpleNamespace(symbol="BTCUSDC", asset_class="crypto")
    assert _position_limit_breached(SimpleNamespace(positions=(one,)), policy) is False
    assert _position_limit_breached(SimpleNamespace(positions=(one, one)), policy) is True
    assert _position_limit_breached(None, policy) is False
