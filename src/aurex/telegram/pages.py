"""Read-only Telegram dashboard pages from injected public providers."""

from dataclasses import dataclass
import html
from typing import Protocol


class DashboardProvider(Protocol):
    async def snapshot(self): ...


@dataclass(frozen=True)
class DashboardPage:
    title: str
    lines: tuple[str, ...]

    def render(self):
        body = "\n".join(self.lines)
        return f"<b>AUREX | {html.escape(self.title)}</b>\n\n{body}".strip()


class OperatorDashboardService:
    def __init__(self, providers: dict[str, DashboardProvider]):
        self.providers = dict(providers)

    async def page(self, name):
        provider = self.providers.get(name)
        if provider is None:
            return DashboardPage(name.title(), ("Not Configured",))
        value = await provider.snapshot()
        if value is None:
            return DashboardPage(name.title(), ("Unavailable",))
        if hasattr(value, "__dict__"):
            items = value.__dict__.items()
        elif isinstance(value, dict):
            items = value.items()
        else:
            return DashboardPage(name.title(), (str(value),))
        return DashboardPage(
            name.title(),
            tuple(
                f"<b>{html.escape(str(key).replace('_', ' ').title())}:</b> "
                f"{html.escape(_display(val))}"
                for key, val in items
            ),
        )


def _display(value):
    if isinstance(value, dict):
        return ", ".join(f"{key}: {item}" for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        return ", ".join(str(item) for item in value)
    return str(value)
