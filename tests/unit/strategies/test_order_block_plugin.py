from aurex.plugins import PluginCo…8023 tokens truncated…, payload):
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
