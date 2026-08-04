"""Telegram-safe demo/live account preference flow with explicit risk warning."""

NFA_RISK_WARNING = (
    "AUREX is not financial advice. Trading CFDs, forex, metals, crypto, or any leveraged product "
    "can cause substantial losses. Past performance and AI scores do not guarantee future results. "
    "Use Demo for validation first. Live mode requires your explicit acceptance and you remain fully "
    "responsible for account, broker, risk, and trade outcomes."
)


class TelegramAccountModeService:
    """Edits non-secret runtime preferences only after operator warning acceptance."""

    def __init__(self, profile_editor, readiness=None, acceptance_callback=None):
        self.profile_editor = profile_editor
        self.readiness = readiness
        self.acceptance_callback = acceptance_callback
        self._pending: dict[str, dict[str, object]] = {}

    def warning(self, user_id: str, mode: str, changes: dict[str, object] | None = None) -> str:
        if mode not in {"demo", "live"}:
            raise ValueError("Only demo or live can be selected by operators.")
        self._pending[user_id] = {"runtime_mode": mode, **(changes or {})}
        return (
            "Trading Risk Warning\n\n"
            f"Requested Mode: {mode.title()}\n\n"
            f"{NFA_RISK_WARNING}\n\n"
            "Use the accept button only if you understand and agree."
        )

    def edit_account_preferences(self, user_id: str, mode: str, account_reference: str, broker_reference: str, server_reference: str) -> str:
        """Stage non-secret account references for demo/live profile editing."""
        return self.warning(
            user_id,
            mode,
            {
                "account_id": account_reference,
                "broker": broker_reference,
                "server": server_reference,
            },
        )

    async def accept(self, user_id: str):
        changes = self._pending.get(user_id)
        if not changes:
            raise ValueError("No pending account/mode change.")
        if changes.get("runtime_mode") == "live":
            if self.readiness is None:
                raise RuntimeError("Live mode requires readiness validation.")
            report = await self.readiness.validate()
            if not report.pipeline_allowed:
                raise RuntimeError("Live mode requires runtime readiness to pass.")
        self._pending.pop(user_id, None)
        profile = self.profile_editor.update(changes)
        if self.acceptance_callback:
            result = self.acceptance_callback(user_id, profile.runtime_mode)
            if hasattr(result, "__await__"):
                await result
        return profile

    def cancel(self, user_id: str) -> None:
        self._pending.pop(user_id, None)
