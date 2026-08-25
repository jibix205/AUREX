from types import SimpleNamespace

import pytest

from aurex.runtime.app import _execute_manual_order, _prepare_manual_order


class _Broker:
    is_connected = True

    async def inspect_capabilities(self):
        return SimpleNamespace(
            symbols=(
                SimpleNamespace(
                    canonical_symbol="XAUUSDC",
                    broker_symbol="XAUUSDc",
                    trading_allowed=False,
                ),
            )
        )

    async def probe_symbol(self, symbol):
        return {"selected": True, "tick": {"bid": 2000.0, "ask": 2000.2}}


def _profile():
    return SimpleNamespace(
        enabled_symbols=("XAUUSDC",),
        symbol_configuration={"XAUUSDC": {"broker_symbol": "XAUUSDc"}},
    )


def _container():
    return SimpleNamespace(
        broker=_Broker(),
        runtime_symbol_readiness=(),
        runtime_ready_symbols=(),
    )


@pytest.mark.asyncio
async def test_manual_order_preparation_rejects_blocked_configured_symbol():
    result = await _prepare_manual_order(
        {"symbol": "XAUUSDC", "direction": "BUY"}, _container(), _profile()
    )

    assert result["prepared"] is False
    assert "currently blocked" in result["reason"]


@pytest.mark.asyncio
async def test_manual_order_execution_rejects_blocked_symbol_before_pipeline():
    container = _container()
    container.trading_pipeline = SimpleNamespace()
    result = await _execute_manual_order(
        {"symbol": "XAUUSDC"}, container, _profile()
    )

    assert result["success"] is False
    assert "currently blocked" in result["message"]
