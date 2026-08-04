"""Stable dependency-inversion contracts for future plugins and adapters."""

from aurex.core.contracts.ai_decision import AIDecisionEngine
from aurex.core.contracts.broker import BrokerAdapter
from aurex.core.contracts.strategy import StrategyPlugin

__all__ = ["AIDecisionEngine", "BrokerAdapter", "StrategyPlugin"]
