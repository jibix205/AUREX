"""Readiness-gated, authoritative AccountRiskSnapshot provider."""
from dataclasses import dataclass
from typing import Protocol

from aurex.risk import AccountRiskSnapshot


@dataclass(frozen=True)
class AccountRiskReadiness:
    ready: bool
    snapshot: AccountRiskSnapshot | None
    missing_fields: tuple[str, ...] = ()
    explanation: str = ""


class AccountRiskStateProvider(Protocol):
    """The sole runtime boundary allowed to return a complete AccountRiskSnapshot."""
    async def readiness(self, account_id: str) -> AccountRiskReadiness: ...


class HistoricalRiskStateSource(Protocol):
    """Storage-agnostic source for derived authoritative risk history."""
    async def state(self, account_id: str) -> dict[str, object] | None: ...


class AccountSnapshotProvider:
    """Combines current broker state with injected historical risk state; never guesses."""
    def __init__(self, broker, history: HistoricalRiskStateSource) -> None:
        self._broker, self._history = broker, history

    async def readiness(self, account_id: str) -> AccountRiskReadiness:
        report = await self._broker.inspect_capabilities()
        historical = await self._history.state(account_id)
        if historical is None:
            return AccountRiskReadiness(False, None, ("historical_risk_state",), "Historical risk state is unavailable.")
        required = ("daily_risk_used_percent", "weekly_loss_percent", "monthly_loss_percent", "peak_equity", "floating_drawdown_percent", "positions")
        missing = tuple(key for key in required if key not in historical)
        if missing:
            return AccountRiskReadiness(False, None, missing, "Historical risk state is incomplete.")
        account = report.account
        try:
            snapshot = AccountRiskSnapshot(account_id=account_id, balance=account.balance, equity=account.equity,
                free_margin=account.free_margin, used_margin=(account.equity - account.free_margin),
                leverage=account.leverage,
                daily_risk_used_percent=historical["daily_risk_used_percent"], weekly_loss_percent=historical["weekly_loss_percent"],
                monthly_loss_percent=historical["monthly_loss_percent"], peak_equity=historical["peak_equity"],
                floating_drawdown_percent=historical["floating_drawdown_percent"], positions=tuple(historical["positions"]))
        except Exception as error:
            return AccountRiskReadiness(False, None, ("normalized_account_risk_snapshot",), str(error))
        return AccountRiskReadiness(True, snapshot)
