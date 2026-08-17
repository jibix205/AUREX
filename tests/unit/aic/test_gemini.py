import asyncio
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai.errors import ClientError, ServerError

from aurex.aic.gemini import (
    AurexGenerativeIntelligence,
    ConfidenceLevel,
    GeminiIntelligenceProvider,
    IntelligenceRequest,
    IntelligenceResult,
)


class Knowledge:
    def __init__(self):
        self.rows = {}

    def list_knowledge(self, category, account_id=None):
        return [value for (stored_category, _, stored_account), value in self.rows.items()
                if stored_category == category and stored_account == (account_id or "")]

    def get_knowledge(self, category, key, account_id=None):
        return self.rows.get((category, key, account_id or ""))

    def upsert_knowledge(self, category, key, payload, observed_at, account_id=None, source_event_id=None):
        self.rows[(category, key, account_id or "")] = payload


class Services:
    profile_provider = None

    def records(self, entities, limit):
        return ()


class Provider:
    available = True

    def __init__(self, result):
        self.result = result
        self.requests = []

    async def generate(self, request):
        self.requests.append(request)
        return self.result


class GeminiModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def generate_content(self, *, model, contents, config):
        self.calls.append((model, contents, config))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return SimpleNamespace(text=response)


def fake_client(models):
    return SimpleNamespace(aio=SimpleNamespace(models=models))


def test_gemini_parser_enforces_confidence_thresholds():
    result = GeminiIntelligenceProvider._parse(
        '{"answer":"Visible uptrend.","confidence":"High","confidence_score":72,'
        '"grounded":true,"tags":["gold"]}'
    )
    assert result.confidence is ConfidenceLevel.MEDIUM
    assert result.grounded is True


def test_gemini_control_parser_builds_only_allowlisted_commands():
    directive = GeminiIntelligenceProvider._parse_control(
        '{"action":"manual_order","symbol":"BTCUSDC","timeframe":"M15",'
        '"direction":"sell","lot":"0.1","confidence_score":94,"reason":"explicit request"}'
    )
    assert directive is not None
    assert directive.command == "Sell BTCUSDC M15 with 0.1 lot"
    assert GeminiIntelligenceProvider._parse_control(
        '{"action":"withdraw","confidence_score":100}'
    ) is None
    normalized = GeminiIntelligenceProvider._parse_control(
        '{"action":"close_all","confidence_score":1.0,"reason":"explicit"}'
    )
    assert normalized is not None and normalized.confidence_score == 100
    risk = GeminiIntelligenceProvider._parse_control(
        '{"action":"set_risk","risk_percent":"1.5","confidence_score":96}'
    )
    assert risk is not None and risk.command == "set risk per trade to 1.5%"


def test_gemini_uses_stable_fallback_after_retryable_server_error():
    async def run():
        models = GeminiModels([
            ServerError(503, {"error": {"status": "UNAVAILABLE", "message": "busy"}}),
            (
                '{"answer":"Visible pullback.","confidence":"Medium","confidence_score":68,'
                '"grounded":true,"topic":"chart","category":"analysis","outcome":"answered",'
                '"tags":["chart"],"related_module":"aic"}'
            ),
        ])
        provider = GeminiIntelligenceProvider("test", client=fake_client(models))

        result = await provider.generate(IntelligenceRequest(question="Analyze this chart"))

        assert result.answer == "Visible pullback."
        assert [call[0] for call in models.calls] == ["gemini-3.6-flash", "gemini-3.5-flash"]
        assert models.calls[0][2].temperature is None

    asyncio.run(run())


def test_gemini_does_not_fallback_on_non_retryable_client_error():
    async def run():
        models = GeminiModels([
            ClientError(403, {"error": {"status": "PERMISSION_DENIED", "message": "denied"}})
        ])
        provider = GeminiIntelligenceProvider("test", client=fake_client(models))

        with pytest.raises(ClientError):
            await provider.generate(IntelligenceRequest(question="Analyze this chart"))

        assert [call[0] for call in models.calls] == ["gemini-3.6-flash"]

    asyncio.run(run())


def test_retrieval_precedes_provider_and_grounded_high_result_is_reused(tmp_path: Path):
    async def run():
        (tmp_path / "README.md").write_text("Gold chart analysis follows AUREX risk controls.")
        knowledge = Knowledge()
        knowledge.upsert_knowledge(
            "market_structure", "gold", {"symbol": "XAUUSDC", "trend": "up"},
            datetime.now(UTC),
        )
        provider = Provider(IntelligenceResult(
            "The visible structure is bullish but needs confirmation.", ConfidenceLevel.HIGH,
            86, True, topic="gold chart", tags=("gold", "structure"),
        ))
        layer = AurexGenerativeIntelligence(
            provider, services=Services(), knowledge=knowledge, root=tmp_path
        )
        first = await layer.answer("Explain the Gold chart")
        second = await layer.answer("Explain the Gold chart")
        assert "Confidence:</b> High" in first
        assert "validated AUREX cache" in second
        assert len(provider.requests) == 1
        assert provider.requests[0].evidence[0].startswith("AUREX KNOWLEDGE LOG")
        assert any(item.startswith("AUREX INTERNAL DOCUMENTATION") for item in provider.requests[0].evidence)

    asyncio.run(run())


def test_image_bytes_are_sent_to_provider_with_aurex_evidence(tmp_path: Path):
    async def run():
        image = tmp_path / "chart.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\nchart")
        provider = Provider(IntelligenceResult(
            "Visible chart evidence only.", ConfidenceLevel.MEDIUM, 65, True
        ))
        layer = AurexGenerativeIntelligence(
            provider, services=Services(), knowledge=Knowledge(), root=tmp_path
        )
        response = await layer.answer("Analyze Gold M15", image_path=image)
        assert "Medium (65%)" in response
        assert provider.requests[0].image == image.read_bytes()
        assert provider.requests[0].image_mime_type == "image/png"

    asyncio.run(run())


def test_low_confidence_requests_clarification(tmp_path: Path):
    async def run():
        provider = Provider(IntelligenceResult(
            "The screenshot is unreadable.", ConfidenceLevel.LOW, 20, False
        ))
        layer = AurexGenerativeIntelligence(
            provider, services=Services(), knowledge=Knowledge(), root=tmp_path
        )
        response = await layer.answer("Analyze this")
        assert "Clarification needed" in response
        assert "Low (20%)" in response

    asyncio.run(run())


def test_missing_key_fails_gracefully_without_calling_provider(tmp_path: Path):
    async def run():
        layer = AurexGenerativeIntelligence(
            GeminiIntelligenceProvider(""), services=Services(), knowledge=Knowledge(), root=tmp_path
        )
        response = await layer.answer("Analyze Gold")
        assert "Gemini is not configured" in response

    asyncio.run(run())
