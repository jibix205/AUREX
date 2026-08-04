from datetime import UTC, datetime
from decimal import Decimal

from aurex.paper_validation import PaperTrade
from aurex.reports import ReportExporter, ReportingService
from aurex.strategy_performance import TradeOutcome


class Storage:
    def __init__(self, outcomes):
        self.outcomes = outcomes

    def load_trade_outcomes(self):
        return self.outcomes

    def append_trade_outcome(self, outcome):
        raise AssertionError("reports must be read-only")


class Knowledge:
    def list_knowledge(self, category, account_id=None):
        return {
            "risk_decision": ({"decision": {"approved": True}},),
            "strategy_orchestration": ({"strategy": "gold"},),
            "news_impact": ({"event": "nfp"},),
        }.get(category, ())


def outcome(trade_id, symbol, strategy, profit, result):
    now = datetime(2026, 7, 30, 1, tzinfo=UTC)
    return TradeOutcome(
        trade=PaperTrade(
            trade_id=trade_id,
            symbol=symbol,
            strategy_id=strategy,
            opened_at=now,
            closed_at=now,
            entry=Decimal("1.0"),
            exit=Decimal("1.1"),
            volume=Decimal("0.10"),
            profit=Decimal(profit),
            rr=Decimal("1.5"),
            outcome=result,
        ),
        execution_mode="paper",
        timeframe="M5",
        session="london",
    )


def test_reporting_service_builds_read_only_public_reports():
    service = ReportingService(
        Storage(
            (
                outcome("one", "XAUUSDC", "gold", "2", "take_profit"),
                outcome("two", "BTCUSDC", "btc", "-1", "stop_loss"),
                outcome("three", "XAUUSDC", "gold", "1", "manual_close"),
            )
        )
    )
    bundle = service.bundle(datetime(2026, 7, 30, 1, tzinfo=UTC))
    assert len(bundle.trade_journal) == 3
    assert bundle.paper_performance.trades == 3
    assert bundle.paper_performance.net_profit == Decimal("2")
    assert bundle.strategy_comparison.performance_by_strategy["gold"].wins == 2
    assert bundle.symbol_comparison.performance_by_symbol["BTCUSDC"].losses == 1
    assert bundle.drawdown_report.maximum_drawdown == Decimal("1")
    assert bundle.daily_report and bundle.weekly_report and bundle.monthly_report
    assert bundle.adaptive_performance_report["strategies"] == ("btc", "gold")


def test_report_exporters_produce_csv_and_pdf_bytes():
    bundle = ReportingService(
        Storage((outcome("one", "XAUUSDC", "gold", "2", "take_profit"),))
    ).bundle()
    csv_text = ReportExporter.csv(bundle)
    pdf_bytes = ReportExporter.pdf(bundle)
    assert "trade_id,symbol,strategy_id" in csv_text
    assert "one,XAUUSDC,gold" in csv_text
    assert pdf_bytes.startswith(b"%PDF-1.4")


def test_reporting_service_includes_persisted_public_journals():
    bundle = ReportingService(
        Storage((outcome("one", "XAUUSDC", "gold", "2", "take_profit"),)),
        Knowledge(),
    ).bundle()
    assert bundle.risk_journal == ({"decision": {"approved": True}},)
    assert bundle.strategy_journal == ({"strategy": "gold"},)
    assert bundle.news_impact_report == ({"event": "nfp"},)
