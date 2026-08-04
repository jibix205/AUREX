"""Telegram intelligence cards, pagination, media, memory, patterns, and replay."""

import html
from pathlib import Path

from aurex.aic.memory import MemoryQuery


def intelligence_menu():
    return {
        "inline_keyboard": [
            [
                {"text": "Overview", "callback_data": "aurex:intelligence"},
                {"text": "Memory", "callback_data": "aurex:memory"},
            ],
            [
                {"text": "Patterns", "callback_data": "aurex:patterns"},
                {"text": "Replay", "callback_data": "aurex:replay"},
            ],
            [
                {"text": "Refresh", "callback_data": "aurex:refresh:intelligence"},
                {"text": "Dashboard", "callback_data": "aurex:dashboard"},
            ],
        ]
    }


class TelegramIntelligenceService:
    def __init__(self, transport, memory, patterns, replay, reports, confidence=None):
        self.transport = transport
        self.memory = memory
        self.patterns = patterns
        self.replay = replay
        self.reports = reports
        self.confidence = confidence

    def memory_page(self, account_id: str | None = None, page: int = 0, page_size: int = 5) -> str:
        records = self.memory.search(MemoryQuery(account_id=account_id, limit=10_000))
        start = max(0, page) * page_size
        selected = records[start : start + page_size]
        lines = ["<b>AUREX Intelligence Memory</b>", ""]
        for record in selected:
            lines.append(
                f"<b>{html.escape(record.symbol)} | {html.escape(record.outcome.upper())}</b>\n"
                f"{html.escape(record.strategy)} | {record.pattern.value.replace('_', ' ').title()}\n"
                f"Confidence {record.confidence:.0f}% | P/L {record.profit}"
            )
        if not selected:
            lines.append("No matching trade intelligence records.")
        lines.append(f"\nPage {page + 1}")
        return "\n\n".join(lines)

    def pattern_page(self, account_id: str | None = None) -> str:
        rows = self.patterns.statistics(account_id)
        lines = ["<b>AUREX Pattern Intelligence</b>", ""]
        lines.extend(
            f"<b>{row.pattern.value.replace('_', ' ').title()}</b>\n"
            f"{row.trades} trades | {row.win_rate:.0%} win rate | P/L {row.net_profit}"
            for row in sorted(rows, key=lambda item: item.net_profit, reverse=True)
        )
        return "\n\n".join(lines) if rows else "<b>AUREX Pattern Intelligence</b>\n\nNo pattern history yet."

    def replay_page(self, record, lifecycle=()) -> str:
        replay = self.replay.build(record, lifecycle)
        lines = [f"<b>AUREX Trade Replay</b>\nTrade {html.escape(record.trade_id)}", ""]
        lines.extend(
            f"<b>{event.timestamp:%d %b %H:%M} | {html.escape(event.title)}</b>\n"
            + html.escape(", ".join(f"{key}: {value}" for key, value in event.details.items()))
            for event in replay.timeline
        )
        return "\n\n".join(lines)

    @staticmethod
    def report_card(report) -> str:
        return (
            f"<b>AUREX {report.period.title()} Intelligence Report</b>\n\n"
            f"Trades: <b>{report.trades}</b>\n"
            f"Net P/L: <b>{report.net_profit}</b>\n"
            f"Win rate: <b>{report.win_rate:.1%}</b>\n"
            f"Maximum drawdown: <b>{report.maximum_drawdown}</b>\n\n"
            f"Best strategy: {html.escape(report.best_strategy or 'N/A')}\n"
            f"Best session: {html.escape(report.best_session or 'N/A')}\n"
            f"Best pattern: {html.escape(report.most_profitable_pattern.value if report.most_profitable_pattern else 'N/A')}"
        )

    async def send_annotated_chart(self, chat_id: str, image: Path, caption: str) -> None:
        await self.transport.send_photo(chat_id, image, caption=caption, parse_mode="HTML")
