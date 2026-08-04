import asyncio
from types import SimpleNamespace

from aurex.execution.policy import RuntimeModeExecutionPolicy


class _Adapter:
    def __init__(self, name):
        self.name = name
        self.calls = 0

    async def submit(self, request):
        self.calls += 1
        return {"accepted": True, "adapter": self.name}


def test_runtime_mode_policy_routes_paper_without_touching_broker_account_type():
    async def scenario():
        paper, demo, live = _Adapter("paper"), _Adapter("demo"), _Adapter("live")

        async def account_type():
            raise AssertionError("paper execution must not require a broker account type")

        policy = RuntimeModeExecutionPolicy(
            lambda: SimpleNamespace(runtime_mode="paper"), paper, demo, live, account_type
        )
        result = await policy.submit(object())
        assert result["adapter"] == "paper"
        assert paper.calls == 1

    asyncio.run(scenario())


def test_runtime_mode_policy_requires_real_account_for_live_execution():
    async def scenario():
        policy = RuntimeModeExecutionPolicy(
            lambda: SimpleNamespace(runtime_mode="live"),
            _Adapter("paper"),
            _Adapter("demo"),
            _Adapter("live"),
            lambda: _account_type("demo"),
        )
        result = await policy.submit(object())
        assert not result["accepted"]
        assert "real account" in result["message"]

    asyncio.run(scenario())


async def _account_type(value):
    return value
