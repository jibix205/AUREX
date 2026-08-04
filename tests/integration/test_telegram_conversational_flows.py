import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from aurex.aic.models import PatternKind, TradeIntelligenceRecord
from aurex.market.models import Timeframe
from aurex.telegram.intelligence import AurexConversationAssistant, AurexIntentRouter
from aurex.telegram.state import TelegramStateRepository


def record(chart):
    return TradeIntelligenceRecord(
        trade_id="123456",
        account_id="demo",
        symbol="XAUUSDC",
        broker="broker",
        strategy="gold_trend",
        timeframe=Timeframe.H1,
        opened_at=datetime.now(UTC),
        entry=Decimal("4053.49"),
        volume=Decimal("0.02"),
        direction="sell",
        pattern=PatternKind.LIQUIDITY_SWEEP,
        confidence=87,
        ai_explanation="H1 trend bearish\nM15 structure bearish\nLiquidity swept",
        chart_during=(chart,),
    )


class Services:
    def __init__(self, chart, mode="demo"):
        self.item = record(chart)
        self.mode = mode
        self.executions = []

    def profile_provider(self):
        return SimpleNamespace(runtime_mode=self.mode, risk_policy=SimpleNamespace(risk_per_trade_percent=0.5))

    async def snapshot(self, name): return {"Status": "Ready"}
    async def positions(self): return [{"ticket": 91, "symbol": "XAUUSDm", "volume": 0.02, "price_open": 4053.49, "sl": 4060, "tp": 4040}]
    async def orders(self): return []
    def record(self, trade_id=None, symbol=None): return self.item
    def records(self, entities, limit=10): return (self.item,)
    async def analyze(self, symbol, timeframe):
        analysis = SimpleNamespace(analysis_id="analysis", market_bias="bearish", confidence_score=87, trend_strength=80, institutional_structure=("liquidity", "bos"))
        vision = SimpleNamespace(annotated_path=self.item.chart_during[0])
        artifact = SimpleNamespace(path=self.item.chart_during[0])
        return analysis, vision, artifact
    def latest_chart(self, item=None): return self.item.chart_during[0]
    def report(self, period): return None
    def patterns(self): return ()
    def replay(self, item):
        event = SimpleNamespace(title="Entry", details={"price": "4053.49"})
        return SimpleNamespace(timeline=(event,))
    async def rejection(self): return {"Reason": "maximum positions"}
    async def execute(self, action, payload):
        self.executions.append((action, payload["idempotency_key"]))
        return "accepted"


def test_analysis_chart_explanation_and_replay_follow_up(tmp_path):
    async def run():
        chart = tmp_path / "chart.png"; chart.write_bytes(b"png")
        assistant = AurexConversationAssistant(AurexIntentRouter(), Services(chart), TelegramStateRepository(tmp_path / "state.json"))
        analysis = await assistant.respond("1", "Analyze Gold H1", authorized_admin=True)
        assert "87%" in analysis.text
        chart_response = await assistant.respond("1", "Show the chart", authorized_admin=True)
        assert chart_response.media == chart
        explanation = await assistant.respond("1", "Why?", authorized_admin=True)
        assert "Liquidity swept" in explanation.text
        replay = await assistant.respond("1", "Replay it", authorized_admin=True)
        assert "4053.49" in replay.text

    asyncio.run(run())


def test_live_close_requires_two_confirmations_and_executes_once(tmp_path):
    async def run():
        chart = tmp_path / "chart.png"; chart.write_bytes(b"png")
        services = Services(chart, mode="live")
        assistant = AurexConversationAssistant(AurexIntentRouter(), services, TelegramStateRepository(tmp_path / "state.json"))
        review = await assistant.respond("1", "Close the Gold trade", authorized_admin=True)
        assert "#91" in review.text and services.executions == []
        first = await assistant.respond("1", "confirm", authorized_admin=True)
        assert "confirm again" in first.text.lower() and services.executions == []
        await assistant.respond("1", "confirm", authorized_admin=True)
        assert len(services.executions) == 1
        await assistant.respond("1", "confirm", authorized_admin=True)
        assert len(services.executions) == 1

    asyncio.run(run())
