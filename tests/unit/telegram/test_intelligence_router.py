import asyncio
from decimal import Decimal
from types import SimpleNamespace

from aurex.telegram.intelligence import (
    AurexConversationAssistant,
    AurexEntityExtractor,
    AurexIntentRouter,
)
from aurex.telegram.state import TelegramStateRepository


class Services:
    profile_provider = staticmethod(lambda: SimpleNamespace(runtime_mode="demo"))
    async def snapshot(self, name): return {"Status": "Ready", "Source": name}
    async def positions(self): return [{"ticket": 77, "symbol": "XAUUSDm", "volume": 0.02, "profit": 1.5}]
    async def orders(self): return []
    def record(self, trade_id=None, symbol=None): return None
    def records(self, entities, limit=10): return ()
    async def analyze(self, symbol, timeframe): return None
    def latest_chart(self, record=None): return None
    def report(self, period): return None
    def patterns(self): return ()
    def replay(self, record): return None
    async def rejection(self): return {"Reason": "maximum positions"}
    async def execute(self, action, payload): return f"{action} completed"


def test_entity_aliases_timeframes_and_typo_matching():
    extractor = AurexEntityExtractor()
    entities = extractor.extract("Analyze Gold on one hour")
    assert entities.symbol == "XAUUSDC" and entities.timeframe == "H1"
    entities = extractor.extract("Chart BTCUSDm M15")
    assert entities.symbol == "BTCUSDC" and entities.timeframe == "M15"
    router = AurexIntentRouter(extractor)
    assert router.match("show open trdes").name == "positions"
    assert router.match("Why was my last order rejected?").name == "rejection"
    assert router.match("Hello").name == "greeting"
    assert router.match("How are you?").name == "greeting"
    assert router.match("What are today's trade?").name == "today_trades"
    assert router.match("MT5").name == "account"
    assert router.match("Balance").name == "account"
    assert router.match("guide").name == "capabilities"
    assert router.match("How do I use AUREX?").name == "capabilities"
    assert router.match("Trading").name == "trading_desk"
    assert router.match("Portfolio").name == "portfolio_desk"
    assert router.match("Analysis").name == "analysis_desk"
    assert router.match("Reports").name == "reports_desk"
    assert router.match("Settings").name == "settings_desk"
    assert router.match("Charts").name == "charts_desk"
    assert router.match("Place a buy trade on bitcoin").name == "action_manual_order"
    assert router.match("What is the max risk per trade?").name == "risk"
    assert router.match("What trades are active?").name == "positions"
    assert router.match("Check the MT5, are there any actual trades?").name == "positions"
    assert router.match("Close all active trades").name == "action_close_all"
    assert router.match("Close", previous_intent="positions").name == "action_close_all"
    risk_change = router.match("Set risk per trade to 1.25%")
    assert risk_change.name == "action_set_risk" and risk_change.entities.risk_percent == Decimal("1.25")
    strategy_change = router.match("Disable strategy demo_opportunity_momentum")
    assert strategy_change.name == "action_disable_strategy"
    assert strategy_change.entities.strategy_id == "demo_opportunity_momentum"
    alert = router.match("Alert me when bitcoin gets ti 63900")
    assert alert.name == "action_price_alert" and alert.entities.target_price == 63900
    doubled = router.match("Buy btc twice the normal lot size")
    assert doubled.name == "action_manual_order" and doubled.entities.lot_multiplier == 2
    exact_lot = router.match("Sell bitcoin with 0.5 lot")
    assert exact_lot.name == "action_manual_order" and exact_lot.entities.requested_lot == Decimal("0.5")
    crypto = router.match("Analyze Ethereum 5m")
    assert crypto.name == "analyze" and crypto.entities.symbol == "ETHUSD"
    assert crypto.entities.timeframe == "M5"


def test_unknown_clarifies_and_actions_require_confirmation(tmp_path):
    async def run():
        states = TelegramStateRepository(tmp_path / "states.json")
        assistant = AurexConversationAssistant(AurexIntentRouter(), Services(), states)
        unknown = await assistant.respond("1", "tell me something unusual about aurex", authorized_admin=True)
        assert unknown.intent == "clarification"
        pending = await assistant.respond("1", "pause trading", authorized_admin=True)
        assert "Nothing has been executed" in pending.text
        cancelled = await assistant.respond("1", "cancel", authorized_admin=True)
        assert "No system state was changed" in cancelled.text
        unauthorized = await assistant.respond("2", "pause trading", authorized_admin=False)
        assert "Authorization required" in unauthorized.text

    asyncio.run(run())


def test_rejected_confirmed_action_is_not_reported_as_completed(tmp_path):
    class RejectedServices(Services):
        async def execute(self, action, payload):
            if action == "prepare_manual_order":
                return {
                    "prepared": True, "symbol": "BTCUSDC", "direction": "sell",
                    "timeframe": "M5", "entry": "65000", "stop_loss": "65500",
                    "take_profit": "64000", "volume": "fixed lot 0.5",
                }
            return {
                "success": False, "title": "Order rejected", "message": "Risk limit exceeded.",
                "suggested_command": "Sell BTCUSDC M5 with 0.06 lot", "safe_lot": "0.06",
            }

    async def run():
        assistant = AurexConversationAssistant(
            AurexIntentRouter(), RejectedServices(), TelegramStateRepository(tmp_path / "states.json")
        )
        await assistant.respond("1", "Sell bitcoin with 0.5 lot", authorized_admin=True)
        response = await assistant.respond("1", "confirm", authorized_admin=True)
        assert "Order rejected" in response.text
        assert "Action completed" not in response.text
        assert response.markup["inline_keyboard"][0][0]["text"] == "Use Safe Lot 0.06"

    asyncio.run(run())


def test_follow_up_context_and_html_safe_position_output(tmp_path):
    async def run():
        states = TelegramStateRepository(tmp_path / "states.json")
        assistant = AurexConversationAssistant(AurexIntentRouter(), Services(), states)
        response = await assistant.respond("1", "Show open trades", authorized_admin=True)
        assert "XAUUSDm" in response.text and "{'ticket'" not in response.text
        await assistant.respond("1", "Analyze Gold H1", authorized_admin=True)
        state = states.get("1")
        assert state.selected_symbol == "XAUUSDC" and state.selected_timeframe == "H1"
        follow_up = await assistant.respond("1", "What was the confidence?", authorized_admin=True)
        assert follow_up.intent == "confidence"

    asyncio.run(run())


def test_manual_order_is_prepared_then_requires_confirmation(tmp_path):
    class ManualServices(Services):
        def __init__(self):
            self.actions = []

        async def execute(self, action, payload):
            self.actions.append((action, dict(payload)))
            if action == "prepare_manual_order":
                return {
                    "prepared": True, "symbol": "BTCUSDC", "direction": "buy",
                    "timeframe": "M5", "entry": "65000", "stop_loss": "64500",
                    "take_profit": "66000", "volume": "fixed lot 0.02",
                }
            return "Order OPEN by broker."

    async def run():
        services = ManualServices()
        states = TelegramStateRepository(tmp_path / "states.json")
        assistant = AurexConversationAssistant(AurexIntentRouter(), services, states)
        pending = await assistant.respond(
            "1", "Place a buy trade on bitcoin", authorized_admin=True
        )
        assert "Confirm Manual Order" in pending.text
        assert "BTCUSDC" in pending.text and "64500" in pending.text
        assert len(services.actions) == 1
        confirmed = await assistant.respond("1", "confirm", authorized_admin=True)
        assert "Order OPEN by broker" in confirmed.text
        assert [item[0] for item in services.actions] == ["prepare_manual_order", "manual_order"]

    asyncio.run(run())


def test_requested_chart_uses_exact_symbol_and_timeframe(tmp_path):
    async def run():
        image = tmp_path / "gold-m15.png"
        image.write_bytes(b"png")

        class ChartServices(Services):
            def __init__(self):
                self.requests = []

            async def analyze(self, symbol, timeframe):
                self.requests.append((symbol, timeframe))
                analysis = SimpleNamespace(
                    analysis_id="analysis-1",
                    market_bias="bullish",
                    confidence_score=81,
                )
                vision = SimpleNamespace(annotated_path=image)
                artifact = SimpleNamespace(path=image)
                return analysis, vision, artifact

        services = ChartServices()
        states = TelegramStateRepository(tmp_path / "states.json")
        assistant = AurexConversationAssistant(AurexIntentRouter(), services, states)
        response = await assistant.respond("1", "Gold M15 chart", authorized_admin=True)

        assert services.requests == [("XAUUSDC", "M15")]
        assert response.media == image
        assert "XAUUSDC M15" in response.text

    asyncio.run(run())


def test_close_all_positions_requires_confirmation_and_dispatches_all_tickets(tmp_path):
    class CloseServices(Services):
        def __init__(self):
            self.actions = []

        async def positions(self):
            return [
                {"ticket": 101, "symbol": "BTCUSDm", "volume": 0.1, "profit": -2.43},
                {"ticket": 102, "symbol": "BTCUSDm", "volume": 0.13, "profit": -1.64},
            ]

        async def execute(self, action, payload):
            self.actions.append((action, dict(payload)))
            return {"success": True, "title": "All positions closed", "message": "Closed 2."}

    async def run():
        services = CloseServices()
        assistant = AurexConversationAssistant(
            AurexIntentRouter(), services, TelegramStateRepository(tmp_path / "states.json")
        )
        pending = await assistant.respond("1", "Close all active trades", authorized_admin=True)
        assert "Confirm Close All" in pending.text
        assert "#101" in pending.text and "#102" in pending.text
        confirmed = await assistant.respond("1", "confirm", authorized_admin=True)
        assert "All positions closed" in confirmed.text
        assert services.actions[0][0] == "close_all"
        assert services.actions[0][1]["tickets"] == ["101", "102"]

    asyncio.run(run())


def test_ai_control_translation_is_revalidated_by_local_router(tmp_path):
    class Planner:
        async def plan_control(self, question, context=""):
            return SimpleNamespace(command="close all active trades")

    async def run():
        assistant = AurexConversationAssistant(
            AurexIntentRouter(), Services(), TelegramStateRepository(tmp_path / "states.json"),
            ai_layer=Planner(),
        )
        response = await assistant.respond("1", "flatten everything now", authorized_admin=True)
        assert response.intent == "close_all"
        assert "Nothing has been executed yet" in response.text

    asyncio.run(run())


def test_risk_change_is_bounded_confirmed_and_dispatched(tmp_path):
    class RiskServices(Services):
        profile_provider = staticmethod(
            lambda: SimpleNamespace(
                runtime_mode="demo",
                risk_policy=SimpleNamespace(risk_per_trade_percent=Decimal("2")),
            )
        )

        def __init__(self):
            self.actions = []

        async def execute(self, action, payload):
            self.actions.append((action, dict(payload)))
            return {"success": True, "title": "Risk policy updated", "message": "Updated."}

    async def run():
        services = RiskServices()
        assistant = AurexConversationAssistant(
            AurexIntentRouter(), services, TelegramStateRepository(tmp_path / "states.json")
        )
        pending = await assistant.respond("1", "Set risk per trade to 1.25%", authorized_admin=True)
        assert "Current risk:</b> 2%" in pending.text
        assert "Requested risk:</b> 1.25%" in pending.text
        await assistant.respond("1", "confirm", authorized_admin=True)
        assert services.actions[0][0] == "set_risk"
        assert services.actions[0][1]["risk_percent"] == "1.25"
        rejected = await assistant.respond("1", "Set risk to 8%", authorized_admin=True)
        assert "Risk change rejected" in rejected.text
        assert len(services.actions) == 1

    asyncio.run(run())
