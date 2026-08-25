"""In-memory operator conversation/session state; never holds credentials."""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class ConversationState(StrEnum):
    IDLE='idle'
    LOGIN_ACCOUNT='login_account'
    LOGIN_PASSWORD='login_password'
    LOGIN_SERVER='login_server'
    RISK_VALUE='risk_value'
    RISK_CONFIRM='risk_confirm'
    CONFIRM_LIVE='confirm_live'
@dataclass
class OperatorSession:
    user_id: str
    state: ConversationState = ConversationState.IDLE
    values: dict[str, str] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
class SessionManager:
    def __init__(self): self._sessions: dict[str, OperatorSession] = {}
    def get(self, user_id: str) -> OperatorSession: return self._sessions.setdefault(user_id, OperatorSession(user_id))
    def transition(self, user_id: str, state: ConversationState) -> OperatorSession:
        session=self.get(user_id);session.state=state;session.updated_at=datetime.now(UTC);return session
    def clear(self, user_id: str) -> None: self._sessions.pop(user_id, None)
