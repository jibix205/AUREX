"""Persistent per-strategy loss-streak circuit breaker."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from math import ceil
from typing import Any


class StrategyLossCircuitBreaker:
    """Pause only the strategy that reaches its configured consecutive-loss limit."""

    CATEGORY = "strategy_loss_circuit_breaker"
    STATE_KEY = "runtime"
    def __init__(
        self,
        knowledge: Any,
        account_id: str,
        *,
        loss_limit: int = 3,
        pause_duration: timedelta = timedelta(minutes=30),
        clock: Callable[[], datetime] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        if loss_limit < 1:
            raise ValueError("loss_limit must be at least one.")
        if pause_duration <= timedelta(0):
            raise ValueError("pause_duration must be positive.")
        self.knowledge = knowledge
        self.account_id = str(account_id)
        self.loss_limit = loss_limit
        self.pause_duration = pause_duration
        self.clock = clock or (lambda: datetime.now(UTC))
        self.logger = logger or logging.getLogger("aurex.strategy_performance.circuit_breaker")
        self._strategies: dict[str, dict[str, Any]] = {}
        self._processed_trade_ids: list[str] = []
        self._processed: set[str] = set()
        self._load()

    def refresh(self) -> tuple[dict[str, object], ...]:
        """Consume newly closed AIC records and return pause/resume transitions."""
        try:
            records = self.knowledge.list_knowledge("aic_trade", self.account_id)
        except Exception as error:  # noqa: BLE001 - loss protection retains in-memory state
            self.logger.warning(
                "Strategy circuit-breaker history refresh failed: %s", type(error).__name__
            )
            return ()

        now = self._utc(self.clock())
        closed = []
        for payload in records:
            if not isinstance(payload, Mapping) or not payload.get("closed_at"):
                continue
            try:
                closed_at = self._timestamp(payload["closed_at"])
            except (TypeError, ValueError):
                continue
            closed.append((closed_at, str(payload.get("trade_id") or ""), payload))

        transitions: list[dict[str, object]] = []
        changed = False
        for closed_at, trade_id, payload in sorted(closed, key=lambda item: (item[0], item[1])):
            if not trade_id or trade_id in self._processed:
                continue
            transition = self._record(payload, closed_at, now)
            if transition is not None:
                transitions.append(transition)
            self._remember(trade_id)
            changed = True

        for strategy_id in tuple(self._strategies):
            transition = self._expire(strategy_id, now)
            if transition is not None:
                transitions.append(transition)
                changed = True

        if changed:
            self._save(now)
        return tuple(transitions)

    def is_paused(self, strategy_id: str) -> bool:
        now = self._utc(self.clock())
        transition = self._expire(strategy_id, now)
        if transition is not None:
            self._save(now)
        state = self._strategies.get(strategy_id, {})
        paused_until = self._optional_timestamp(state.get("paused_until"))
        return paused_until is not None and paused_until > now

    def strategy_status(self, strategy_id: str) -> dict[str, object]:
        paused = self.is_paused(strategy_id)
        state = self._strategies.get(strategy_id, {})
        paused_until = self._optional_timestamp(state.get("paused_until"))
        now = self._utc(self.clock())
        remaining = 0
        if paused and paused_until is not None:
            remaining = max(1, ceil((paused_until - now).total_seconds() / 60))
        return {
            "strategy_id": strategy_id,
            "paused": paused,
            "consecutive_losses": int(state.get("consecutive_losses") or 0),
            "paused_until": paused_until.isoformat() if paused_until else None,
            "remaining_minutes": remaining,
            "last_trade_id": state.get("last_trade_id"),
        }

    def paused_strategies(self) -> tuple[dict[str, object], ...]:
        return tuple(
            status
            for strategy_id in sorted(self._strategies)
            if (status := self.strategy_status(strategy_id))["paused"]
        )

    def _record(
        self,
        payload: Mapping[str, object],
        closed_at: datetime,
        now: datetime,
    ) -> dict[str, object] | None:
        strategy_id = str(payload.get("strategy") or payload.get("strategy_id") or "").strip()
        if not strategy_id:
            return None
        state = self._strategies.setdefault(strategy_id, self._empty_state())
        self._expire(strategy_id, closed_at, emit=False)

        outcome = str(payload.get("outcome") or "").lower()
        profit = self._decimal(payload.get("profit"))
        is_loss = outcome == "loss" or (profit is not None and profit < 0)
        state["last_trade_id"] = str(payload.get("trade_id") or "")
        state["last_outcome"] = "loss" if is_loss else outcome or "closed"
        state["last_closed_at"] = closed_at.isoformat()
        transition = None
        if is_loss:
            state["consecutive_losses"] = int(state.get("consecutive_losses") or 0) + 1
            if int(state["consecutive_losses"]) >= self.loss_limit:
                current_until = self._optional_timestamp(state.get("paused_until"))
                paused_until = closed_at + self.pause_duration
                if current_until is None or paused_until > current_until:
                    state["paused_until"] = paused_until.isoformat()
                if paused_until > now:
                    transition = self._transition(strategy_id, "paused", state, closed_at)
                    self.logger.warning(
                        "Strategy %s paused until %s after %d consecutive losses.",
                        strategy_id,
                        state["paused_until"],
                        state["consecutive_losses"],
                    )
        else:
            state["consecutive_losses"] = 0

        return transition

    def _expire(
        self,
        strategy_id: str,
        now: datetime,
        *,
        emit: bool = True,
    ) -> dict[str, object] | None:
        state = self._strategies.get(strategy_id)
        if not state:
            return None
        paused_until = self._optional_timestamp(state.get("paused_until"))
        if paused_until is None or paused_until > now:
            return None
        state["paused_until"] = None
        state["consecutive_losses"] = 0
        if not emit:
            return None
        self.logger.info("Strategy %s resumed after its temporary loss pause.", strategy_id)
        return self._transition(strategy_id, "resumed", state, now)

    def _load(self) -> None:
        try:
            payload = self.knowledge.get_knowledge(
                self.CATEGORY, self.STATE_KEY, self.account_id
            )
        except Exception as error:  # noqa: BLE001 - start with safe empty state
            self.logger.warning(
                "Strategy circuit-breaker state load failed: %s", type(error).__name__
            )
            return
        if not isinstance(payload, Mapping):
            return
        strategies = payload.get("strategies")
        if isinstance(strategies, Mapping):
            self._strategies = {
                str(key): dict(value)
                for key, value in strategies.items()
                if isinstance(value, Mapping)
            }
        processed = payload.get("processed_trade_ids")
        if isinstance(processed, list):
            self._processed_trade_ids = [str(item) for item in processed]
            self._processed = set(self._processed_trade_ids)

    def _save(self, observed_at: datetime) -> None:
        payload = {
            "loss_limit": self.loss_limit,
            "pause_minutes": int(self.pause_duration.total_seconds() // 60),
            "processed_trade_ids": self._processed_trade_ids,
            "strategies": self._strategies,
            "updated_at": observed_at.isoformat(),
        }
        try:
            self.knowledge.upsert_knowledge(
                self.CATEGORY,
                self.STATE_KEY,
                payload,
                observed_at,
                self.account_id,
            )
        except Exception as error:  # noqa: BLE001 - in-memory protection remains active
            self.logger.warning(
                "Strategy circuit-breaker state persistence failed: %s", type(error).__name__
            )

    def _remember(self, trade_id: str) -> None:
        self._processed.add(trade_id)
        self._processed_trade_ids.append(trade_id)

    @staticmethod
    def _empty_state() -> dict[str, object]:
        return {
            "consecutive_losses": 0,
            "paused_until": None,
            "last_trade_id": None,
            "last_outcome": None,
            "last_closed_at": None,
        }

    @staticmethod
    def _transition(
        strategy_id: str,
        state_name: str,
        state: Mapping[str, object],
        observed_at: datetime,
    ) -> dict[str, object]:
        return {
            "strategy": strategy_id,
            "state": state_name,
            "consecutive_losses": int(state.get("consecutive_losses") or 0),
            "paused_until": state.get("paused_until"),
            "trade_id": state.get("last_trade_id"),
            "observed_at": observed_at.isoformat(),
        }

    @staticmethod
    def _decimal(value: object) -> Decimal | None:
        try:
            return None if value in (None, "") else Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            return None

    @classmethod
    def _optional_timestamp(cls, value: object) -> datetime | None:
        try:
            return None if value in (None, "") else cls._timestamp(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _timestamp(value: object) -> datetime:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
