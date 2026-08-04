"""CSV and PDF exporters for immutable reports."""
import csv
import io

from aurex.reports.models import ReportBundle


class ReportExporter:
    """Exports reports without accessing runtime services."""

    @staticmethod
    def csv(bundle: ReportBundle) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            (
                "trade_id",
                "symbol",
                "strategy_id",
                "execution_mode",
                "opened_at",
                "closed_at",
                "entry",
                "exit",
                "volume",
                "profit",
                "reward_risk",
                "outcome",
                "timeframe",
                "session",
            )
        )
        for row in bundle.trade_journal:
            writer.writerow(
                (
                    row.trade_id,
                    row.symbol,
                    row.strategy_id,
                    row.execution_mode,
                    row.opened_at.isoformat(),
                    row.closed_at.isoformat() if row.closed_at else "",
                    row.entry,
                    row.exit or "",
                    row.volume,
                    row.profit,
                    row.reward_risk,
                    row.outcome,
                    row.timeframe,
                    row.session,
                )
            )
        return output.getvalue()

    @staticmethod
    def pdf(bundle: ReportBundle) -> bytes:
        text = (
            "AUREX Paper Performance Report\\n"
            f"Trades: {bundle.paper_performance.trades}\\n"
            f"Net Profit: {bundle.paper_performance.net_profit}\\n"
            f"Win Rate: {bundle.paper_performance.win_rate:.2f}\\n"
        )
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects = [
            "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
            "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj",
            "3 0 obj << /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /MediaBox [0 0 612 792] /Contents 5 0 R >> endobj",
            "4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
            f"5 0 obj << /Length {len(stream)} >> stream\n{stream}\nendstream endobj",
        ]
        body = "\n".join(objects)
        return f"%PDF-1.4\n{body}\n%%EOF\n".encode("ascii")
