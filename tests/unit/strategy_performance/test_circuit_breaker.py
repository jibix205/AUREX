from copy import deepcopy
from datetime import UTC, datetime, timedelta

from aurex.strategy_performance import StrategyLossCircuitBreaker


class Knowledge:
    def __init__(self):
        self.trades = []
        self.state = {}

    def list_knowledge(self, category, account_id=None):
        return deepcopy(self.trades) if category == "aic_trade" else []

    def get_knowledge(self, category, key, account_id=None):
        return deepcopy(self.state.get((category, key, account_id)))

    def upsert_knowledge(
        self,
        category,
        key,
        payload,
        observed_at,
        account_id=None,
        source_event_id=None,
    ):
        self.state[(category, key, account_id)] = deepcopy(payload)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def trade(trade_id, strategy, profit, closed_at):
    return {
        "trade_id": trade_id,
        "strategy": strategy,
        "profit": str(profit),
        "outcome": "loss" if profit < 0 else "win",
        "closed_at": closed_at.isoformat(),
    }


def test_three_consecutive_losses_pause_only_that_strategy_and_survive_restart():
    now = datetime(2026, 8, 11, 6, tzinfo=UTC)
    clock = Clock(now)
    knowledge = Knowledge()
    knowledge.trades = [
        trade("l1", "scalper", -1, now - timedelta(minutes=3)),
        trade("l2", "scalper", -2, now - timedelta(minutes=2)),
        trade("l3", "scalper", -3, now - timedelta(minutes=1)),
        trade("o1", "trend", -1, now - timedelta(seconds=30)),
    ]

    breaker = StrategyLossCircuitBreaker(knowledge, "account", clock=clock)
    transitions = breaker.refresh()

    assert breaker.is_paused("scalper") is True
    assert breaker.is_paused("trend") is False
    assert breaker.strategy_status("scalper")["consecutive_losses"] == 3
    assert any(item["strategy"] == "scalper" and item["state"] == "paused" for item in transitions)

    restored = StrategyLossCircuitBreaker(knowledge, "account", clock=clock)
    assert restored.is_paused("scalper") is True

    clock.now += timedelta(minutes=31)
    transitions = restored.refresh()
    assert restored.is_paused("scalper") is False
    assert restored.strategy_status("scalper")["consecutive_losses"] == 0
    assert any(item["strategy"] == "scalper" and item["state"] == "resumed" for item in transitions)


def test_win_breaks_the_loss_sequence():
    now = datetime(2026, 8, 11, 6, tzinfo=UTC)
    knowledge = Knowledge()
    knowledge.trades = [
        trade("1", "momentum", -1, now - timedelta(minutes=5)),
        trade("2", "momentum", -1, now - timedelta(minutes=4)),
        trade("3", "momentum", 1, now - timedelta(minutes=3)),
        trade("4", "momentum", -1, now - timedelta(minutes=2)),
        trade("5", "momentum", -1, now - timedelta(minutes=1)),
    ]

    breaker = StrategyLossCircuitBreaker(knowledge, "account", clock=lambda: now)
    breaker.refresh()

    assert breaker.is_paused("momentum") is False
    assert breaker.strategy_status("momentum")["consecutive_losses"] == 2
