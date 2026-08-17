"""Provider-neutral generative intelligence over read-only AUREX evidence."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import mimetypes
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol


class ConfidenceLevel(StrEnum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


@dataclass(frozen=True)
class IntelligenceRequest:
    question: str
    evidence: tuple[str, ...] = ()
    image: bytes | None = None
    image_mime_type: str | None = None


@dataclass(frozen=True)
class IntelligenceResult:
    answer: str
    confidence: ConfidenceLevel
    confidence_score: float
    grounded: bool
    topic: str = "trading intelligence"
    category: str = "analysis"
    outcome: str = "answered"
    tags: tuple[str, ...] = ()
    related_module: str = "aic"


@dataclass(frozen=True)
class ControlDirective:
    """A provider-proposed command; AUREX still validates and confirms the action."""

    action: str
    command: str
    confidence_score: float
    reason: str = ""


class IntelligenceProvider(Protocol):
    @property
    def available(self) -> bool: ...

    async def generate(self, request: IntelligenceRequest) -> IntelligenceResult: ...


class GeminiIntelligenceProvider:
    """Official Google Gen AI SDK adapter; no AUREX authority is exposed as a tool."""

    DEFAULT_MODEL = "gemini-3.6-flash"
    FALLBACK_MODELS = ("gemini-3.5-flash",)
    RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = DEFAULT_MODEL,
        fallback_models: tuple[str, ...] | None = None,
        client: Any | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.model = model
        self.fallback_models = tuple(
            item for item in (fallback_models or self.FALLBACK_MODELS) if item != model
        )
        self._client = client
        self._logger = logger or logging.getLogger("aurex.aic.gemini")

    @property
    def available(self) -> bool:
        return bool(self._api_key or self._client is not None)

    async def generate(self, request: IntelligenceRequest) -> IntelligenceResult:
        if not self.available:
            raise RuntimeError("Gemini is not configured.")
        client, types = self._resolve_client()
        contents: list[Any] = [self._prompt(request)]
        if request.image is not None:
            contents.append(
                types.Part.from_bytes(
                    data=request.image,
                    mime_type=request.image_mime_type or "image/jpeg",
                )
            )
        config = types.GenerateContentConfig(
            max_output_tokens=2048,
            response_mime_type="application/json",
            response_json_schema=_INTELLIGENCE_RESPONSE_SCHEMA,
            system_instruction=_SYSTEM_INSTRUCTION,
        )
        response = await self._generate_content(client, contents, config)
        return self._parse(str(getattr(response, "text", "") or ""))

    async def plan_control(self, question: str, context: str = "") -> ControlDirective | None:
        """Translate natural language into one allow-listed AUREX command without executing it."""
        if not self.available:
            return None
        client, types = self._resolve_client()
        config = types.GenerateContentConfig(
            max_output_tokens=1024,
            response_mime_type="application/json",
            response_json_schema=_CONTROL_RESPONSE_SCHEMA,
            system_instruction=_CONTROL_SYSTEM_INSTRUCTION,
        )
        response = await self._generate_content(
            client,
            (
                f"CONVERSATION CONTEXT\n{context[:2000] or 'No prior context.'}\n\n"
                f"OPERATOR REQUEST\n{question.strip()}"
            ),
            config,
        )
        return self._parse_control(str(getattr(response, "text", "") or ""))

    async def _generate_content(self, client: Any, contents: Any, config: Any) -> Any:
        models = (self.model, *self.fallback_models)
        for index, model in enumerate(models):
            try:
                response = await client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                if index:
                    self._logger.warning(
                        "Gemini request recovered with fallback model=%s primary=%s",
                        model,
                        self.model,
                    )
                return response
            except Exception as error:
                status = self.error_status(error)
                if index == len(models) - 1 or not self._is_retryable(error, status):
                    raise
                self._logger.warning(
                    "Gemini model=%s returned retryable status=%s; trying fallback model=%s",
                    model,
                    status or type(error).__name__,
                    models[index + 1],
                )
        raise RuntimeError("Gemini model selection failed.")

    def _resolve_client(self):
        try:
            from google import genai
            from google.genai import types
        except ImportError as error:
            raise RuntimeError("The official google-genai package is unavailable.") from error
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(
                    api_version="v1",
                    timeout=60_000,
                    retry_options=types.HttpRetryOptions(
                        attempts=2,
                        initial_delay=0.5,
                        max_delay=2.0,
                        exp_base=2.0,
                        jitter=0.25,
                        http_status_codes=sorted(self.RETRYABLE_STATUS_CODES),
                    ),
                ),
            )
        return self._client, types

    @staticmethod
    def error_status(error: Exception) -> int | None:
        value = getattr(error, "code", None)
        if value is None:
            value = getattr(error, "status_code", None)
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @classmethod
    def _is_retryable(cls, error: Exception, status: int | None = None) -> bool:
        if status in cls.RETRYABLE_STATUS_CODES:
            return True
        return type(error).__name__ in {
            "ConnectError",
            "ConnectTimeout",
            "ReadError",
            "ReadTimeout",
            "ServerError",
            "TimeoutException",
        }

    @staticmethod
    def _prompt(request: IntelligenceRequest) -> str:
        evidence = "\n\n".join(request.evidence) or "No relevant AUREX evidence was available."
        return (
            "USER REQUEST\n"
            f"{request.question.strip()}\n\n"
            "READ-ONLY AUREX EVIDENCE\n"
            f"{evidence[:24000]}\n\n"
            "Return one JSON object with keys answer, confidence, confidence_score, grounded, "
            "topic, category, outcome, tags, related_module. confidence must be High, Medium, "
            "or Low; confidence_score must be 0-100. For chart images, discuss only visible "
            "evidence and clearly distinguish confirmed structure from possibilities."
        )

    @staticmethod
    def _parse(raw: str) -> IntelligenceResult:
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, TypeError) as error:
            raise RuntimeError("Gemini returned an invalid structured response.") from error
        answer = str(payload.get("answer") or "").strip()
        if not answer:
            raise RuntimeError("Gemini returned an empty response.")
        score = max(0.0, min(100.0, float(payload.get("confidence_score", 0))))
        label = str(payload.get("confidence") or "").title()
        confidence = (
            ConfidenceLevel.HIGH if label == "High" and score >= 75
            else ConfidenceLevel.MEDIUM if label in {"High", "Medium"} and score >= 50
            else ConfidenceLevel.LOW
        )
        tags = payload.get("tags") if isinstance(payload.get("tags"), list) else []
        return IntelligenceResult(
            answer=answer,
            confidence=confidence,
            confidence_score=score,
            grounded=bool(payload.get("grounded", False)),
            topic=str(payload.get("topic") or "trading intelligence")[:120],
            category=str(payload.get("category") or "analysis")[:80],
            outcome=str(payload.get("outcome") or "answered")[:80],
            tags=tuple(str(item)[:50] for item in tags[:12]),
            related_module=str(payload.get("related_module") or "aic")[:80],
        )

    @staticmethod
    def _parse_control(raw: str) -> ControlDirective | None:
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return None
        action = str(payload.get("action") or "none").lower()
        allowed = {
            "close_all", "close_position", "manual_order", "pause", "resume", "mute",
            "unmute", "positions", "account", "risk", "performance", "analyze", "chart",
            "price_alert", "set_risk", "enable_strategy", "disable_strategy",
        }
        score = float(payload.get("confidence_score") or 0)
        if 0 < score <= 1:
            score *= 100
        score = max(0.0, min(100.0, score))
        if action not in allowed or score < 75:
            return None
        symbol = str(payload.get("symbol") or "").upper()
        timeframe = str(payload.get("timeframe") or "M5").upper()
        direction = str(payload.get("direction") or "").upper()
        lot = str(payload.get("lot") or "").strip()
        ticket = str(payload.get("ticket") or "").strip()
        target = str(payload.get("target") or "").strip()
        risk_percent = str(payload.get("risk_percent") or "").strip().removesuffix("%")
        strategy_id = str(payload.get("strategy_id") or "").strip()
        commands = {
            "close_all": "close all active trades",
            "pause": "pause trading",
            "resume": "resume trading",
            "mute": "mute alerts",
            "unmute": "unmute alerts",
            "positions": "show open trades",
            "account": "show mt5 account",
            "risk": "show current risk",
            "performance": "show today's performance",
        }
        command = commands.get(action, "")
        if action == "close_position" and ticket.isdigit():
            command = f"close position #{ticket}"
        elif action == "manual_order" and symbol and direction in {"BUY", "SELL"}:
            command = f"{direction.title()} {symbol} {timeframe}" + (f" with {lot} lot" if lot else " trade")
        elif action in {"analyze", "chart"} and symbol:
            command = f"{action.title()} {symbol} {timeframe}"
        elif action == "price_alert" and symbol and target:
            command = f"alert me when {symbol} reaches {target}"
        elif action == "set_risk" and risk_percent:
            command = f"set risk per trade to {risk_percent}%"
        elif action in {"enable_strategy", "disable_strategy"} and strategy_id:
            command = f"{action.removesuffix('_strategy')} strategy {strategy_id}"
        if not command:
            return None
        return ControlDirective(action, command, score, str(payload.get("reason") or "")[:240])


class AurexGenerativeIntelligence:
    """Retrieval-first coordinator with bounded caching and validated learning."""

    KNOWLEDGE_CATEGORIES = (
        "market_structure", "aic_analysis", "aic_vision", "ai_decision",
        "risk_decision", "execution_history", "position_lifecycle",
        "aic_improvement", "aic_report", "aic_pattern_trade", "news_snapshot",
    )
    VALIDATED_CATEGORY = "aic_validated_knowledge"
    CACHE_CATEGORY = "aic_generative_cache"

    def __init__(
        self,
        provider: IntelligenceProvider,
        *,
        services: Any,
        knowledge: Any | None,
        root: Path,
        logger: logging.Logger | None = None,
    ) -> None:
        self.provider = provider
        self.services = services
        self.knowledge = knowledge
        self.root = root
        self.logger = logger or logging.getLogger("aurex.aic.generative")

    async def answer(
        self,
        question: str,
        *,
        entities: Any | None = None,
        image_path: Path | None = None,
    ) -> str:
        try:
            key = self._cache_key(question, image_path)
            cached = self._cached(key)
            if cached:
                return self._card(IntelligenceResult(**cached), source="validated AUREX cache")

            evidence = self._retrieve(question, entities)
            reused = self._validated_solution(question)
            if reused and image_path is None:
                self._increment_reuse(reused)
                result = self._result_from_payload(reused)
                return self._card(result, source="AUREX validated knowledge")

            if not self.provider.available:
                return (
                    "<b>AUREX | Intelligence unavailable</b>\n\n"
                    "Gemini is not configured. Add the key to <code>GEMINI_API_KEY</code> in "
                    "<code>.env</code> and restart AUREX. Existing trading and risk services remain online."
                )

            image, mime_type = self._read_image(image_path)
            result = await self.provider.generate(
                IntelligenceRequest(question=question, evidence=evidence, image=image, image_mime_type=mime_type)
            )
            if result.confidence is ConfidenceLevel.LOW:
                return (
                    "<b>AUREX | Clarification needed</b>\n\n"
                    "The available evidence is not strong enough for a reliable answer. Please name "
                    "the market and timeframe, or upload a clearer chart showing price and timeframe.\n\n"
                    f"<b>Confidence:</b> Low ({result.confidence_score:.0f}%)"
                )
            has_verifiable_source = bool(evidence) or image_path is not None
            if result.confidence is ConfidenceLevel.HIGH and result.grounded and has_verifiable_source:
                self._store_validated(key, question, result, image_path is not None)
            return self._card(result, source="Gemini + AUREX evidence")
        except Exception as error:  # noqa: BLE001 - provider failures must not affect AUREX
            status = GeminiIntelligenceProvider.error_status(error)
            provider_status = str(getattr(error, "status", "") or "unknown")
            self.logger.warning(
                "Generative intelligence request failed: type=%s status=%s provider_status=%s",
                type(error).__name__,
                status or "unknown",
                provider_status,
            )
            return self._failure_card(status)

    async def plan_control(self, question: str, context: str = "") -> ControlDirective | None:
        """Ask the configured provider for a constrained directive; failures remain non-fatal."""
        planner = getattr(self.provider, "plan_control", None)
        if planner is None or not self.provider.available:
            return None
        try:
            return await planner(question, context)
        except Exception as error:  # noqa: BLE001 - control translation must never break Telegram
            self.logger.warning("AI control translation failed: %s", type(error).__name__)
            return None

    def _retrieve(self, question: str, entities: Any | None) -> tuple[str, ...]:
        evidence: list[str] = []
        # Required retrieval order: trade memory, knowledge log, documentation, validated solutions.
        try:
            records = self.services.records(entities, 8) if entities is not None else ()
            if records:
                evidence.append("AUREX MEMORY\n" + "\n".join(
                    f"{item.symbol} {item.timeframe.value} {item.direction} | strategy={item.strategy} "
                    f"confidence={item.confidence:.0f} outcome={item.outcome} pnl={item.profit} "
                    f"explanation={str(item.ai_explanation)[:500]}" for item in records
                ))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            self.logger.debug("AUREX memory retrieval was unavailable.")
        knowledge_rows = self._knowledge_rows()
        if knowledge_rows:
            evidence.append("AUREX KNOWLEDGE LOG\n" + "\n".join(knowledge_rows[:20]))
        docs = self._documentation(question)
        if docs:
            evidence.append("AUREX INTERNAL DOCUMENTATION\n" + "\n".join(docs))
        validated = self._validated_solution(question)
        if validated:
            evidence.append("PREVIOUS VALIDATED SOLUTION\n" + str(validated.get("solution", ""))[:2000])
        return tuple(evidence)

    def _knowledge_rows(self) -> list[str]:
        if self.knowledge is None:
            return []
        account = None
        try:
            account = self.services.profile_provider().account_id
        except (AttributeError, RuntimeError, TypeError, ValueError):
            self.logger.debug("Runtime account scope was unavailable during knowledge retrieval.")
        rows: list[str] = []
        for category in self.KNOWLEDGE_CATEGORIES:
            payloads = self.knowledge.list_knowledge(category, account)
            if account:
                payloads += self.knowledge.list_knowledge(category, None)
            for payload in payloads[-4:]:
                rows.append(f"{category}: {json.dumps(payload, default=str, sort_keys=True)[:1200]}")
        return rows

    def _documentation(self, question: str) -> list[str]:
        terms = self._terms(question)
        if not terms:
            return []
        candidates = [*self.root.glob("*.md"), *(self.root / "docs").rglob("*.md")]
        matches: list[tuple[int, str]] = []
        for path in candidates:
            try:
                content = path.read_text(encoding="utf-8")[:200_000]
            except (OSError, UnicodeError):
                continue
            lowered = content.lower()
            score = sum(lowered.count(term) for term in terms)
            if not score:
                continue
            lines = [line.strip() for line in content.splitlines() if any(term in line.lower() for term in terms)]
            matches.append((score, f"{path.relative_to(self.root)}: {' | '.join(lines[:8])[:1800]}"))
        return [item for _, item in sorted(matches, reverse=True)[:5]]

    def _validated_solution(self, question: str) -> dict[str, Any] | None:
        if self.knowledge is None:
            return None
        terms = self._terms(question)
        best: tuple[float, dict[str, Any]] | None = None
        for payload in self.knowledge.list_knowledge(self.VALIDATED_CATEGORY, None):
            if str(payload.get("confidence")) != ConfidenceLevel.HIGH.value:
                continue
            stored = self._terms(f"{payload.get('topic', '')} {payload.get('problem', '')} {' '.join(payload.get('tags', []))}")
            score = len(terms & stored) / max(1, len(terms))
            if score >= 0.75 and (best is None or score > best[0]):
                best = (score, payload)
        return best[1] if best else None

    def _cached(self, key: str) -> dict[str, Any] | None:
        if self.knowledge is None:
            return None
        payload = self.knowledge.get_knowledge(self.CACHE_CATEGORY, key, None)
        if not payload:
            return None
        try:
            if datetime.fromisoformat(payload["expires_at"]) <= datetime.now(UTC):
                return None
            return self._result_payload(payload["result"])
        except (KeyError, TypeError, ValueError):
            return None

    def _store_validated(self, key: str, question: str, result: IntelligenceResult, has_image: bool) -> None:
        if self.knowledge is None:
            return
        now = datetime.now(UTC)
        payload = {
            "knowledge_key": key,
            "timestamp": now.isoformat(), "topic": result.topic, "category": result.category,
            "problem": question[:1000], "solution": result.answer[:6000],
            "confidence": result.confidence.value, "confidence_score": result.confidence_score,
            "source": "user_image+AUREX_context" if has_image else "AUREX_context+Gemini",
            "outcome": result.outcome, "tags": list(result.tags),
            "related_module": result.related_module, "reuse_count": 0,
            "grounded": True,
        }
        self.knowledge.upsert_knowledge(self.VALIDATED_CATEGORY, key, payload, now)
        self.knowledge.upsert_knowledge(
            self.CACHE_CATEGORY, key,
            {"expires_at": (now + timedelta(hours=12)).isoformat(), "result": self._result_dict(result)},
            now,
        )

    def _increment_reuse(self, payload: dict[str, Any]) -> None:
        if self.knowledge is None:
            return
        key = str(payload.get("knowledge_key") or self._cache_key(str(payload.get("problem", "")), None))
        updated = dict(payload)
        updated["reuse_count"] = int(updated.get("reuse_count", 0)) + 1
        self.knowledge.upsert_knowledge(self.VALIDATED_CATEGORY, key, updated, datetime.now(UTC))

    @staticmethod
    def _read_image(path: Path | None) -> tuple[bytes | None, str | None]:
        if path is None:
            return None, None
        if not path.is_file() or path.stat().st_size > 10 * 1024 * 1024:
            raise ValueError("Uploaded image is unavailable or exceeds 10 MB.")
        mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ValueError("Unsupported image format.")
        return path.read_bytes(), mime_type

    @staticmethod
    def _cache_key(question: str, image_path: Path | None) -> str:
        digest = hashlib.sha256(question.strip().lower().encode("utf-8"))
        if image_path is not None and image_path.is_file():
            digest.update(image_path.read_bytes())
        return digest.hexdigest()

    @staticmethod
    def _terms(value: str) -> set[str]:
        ignored = {"about", "analyze", "could", "please", "show", "that", "the", "this", "what", "with", "your"}
        return {word for word in re.findall(r"[a-z0-9_]{3,}", value.lower()) if word not in ignored}

    @staticmethod
    def _result_dict(result: IntelligenceResult) -> dict[str, Any]:
        return {**result.__dict__, "confidence": result.confidence.value, "tags": list(result.tags)}

    @staticmethod
    def _result_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
        return {**payload, "confidence": ConfidenceLevel(str(payload["confidence"])), "tags": tuple(payload.get("tags", ())) }

    @classmethod
    def _result_from_payload(cls, payload: Mapping[str, Any]) -> IntelligenceResult:
        return IntelligenceResult(
            answer=str(payload["solution"]), confidence=ConfidenceLevel(str(payload["confidence"])),
            confidence_score=float(payload.get("confidence_score", 100)), grounded=True,
            topic=str(payload.get("topic", "trading intelligence")), category=str(payload.get("category", "analysis")),
            outcome=str(payload.get("outcome", "answered")), tags=tuple(payload.get("tags", ())),
            related_module=str(payload.get("related_module", "aic")),
        )

    @staticmethod
    def _card(result: IntelligenceResult, *, source: str) -> str:
        answer = html.escape(result.answer).replace("\n", "\n")
        return (
            f"<b>AUREX | {html.escape(result.topic.title())}</b>\n\n{answer}\n\n"
            f"<b>Confidence:</b> {result.confidence.value} ({result.confidence_score:.0f}%)\n"
            f"<b>Evidence:</b> {html.escape(source)}\n\n"
            "<i>Analysis is informational, not financial advice. Outcomes are never guaranteed; "
            "AUREX risk controls remain authoritative.</i>"
        )

    @staticmethod
    def _failure_card(status: int | None) -> str:
        if status in {401, 403}:
            detail = (
                "Google Gemini rejected the configured credentials. Check the Gemini key and its "
                "API permissions, then restart AUREX."
            )
        elif status == 429:
            detail = (
                "Google Gemini is rate-limited after automatic retries. Wait briefly, then send "
                "the chart again."
            )
        elif status in GeminiIntelligenceProvider.RETRYABLE_STATUS_CODES or (
            status is not None and status >= 500
        ):
            detail = (
                "Google Gemini remained temporarily unavailable after automatic retry and model "
                "fallback. Send the chart again in a moment."
            )
        else:
            detail = (
                "Google Gemini could not complete this analysis. Send the chart again as a clear "
                "JPEG or PNG with the market and timeframe in the caption."
            )
        return (
            "<b>AUREX | Intelligence temporarily unavailable</b>\n\n"
            f"{detail}\n\n"
            "AUREX trading, MT5, risk, and monitoring services were not interrupted."
        )


_SYSTEM_INSTRUCTION = """You are the read-only intelligence layer for AUREX, an algorithmic trading system.
Use AUREX evidence before general reasoning. For chart images, analyze visible market structure, trend,
BOS, CHoCH, liquidity, supply/demand, support/resistance, possible entry areas, stop loss, take profit,
invalidation, and bias when the pixels support them. Never invent prices, symbols, timeframes, indicators,
positions, market data, or news. State when a label or price is unreadable. Explain why a setup is valid or
invalid. Never promise profit or guarantee an outcome. Never issue or execute orders, change risk, reveal
secrets, or override AUREX strategies, risk rules, permissions, or broker decisions. Low confidence requires
a clarification request. Return concise professional plain text inside the requested JSON structure."""


_INTELLIGENCE_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "confidence_score": {"type": "number", "minimum": 0, "maximum": 100},
        "grounded": {"type": "boolean"},
        "topic": {"type": "string"},
        "category": {"type": "string"},
        "outcome": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
        "related_module": {"type": "string"},
    },
    "required": [
        "answer",
        "confidence",
        "confidence_score",
        "grounded",
        "topic",
        "category",
        "outcome",
        "tags",
        "related_module",
    ],
    "additionalProperties": False,
}


_CONTROL_SYSTEM_INSTRUCTION = """You translate an authorized operator's natural language into one constrained
AUREX control directive. You never execute anything. Return JSON only with keys action, symbol, timeframe,
direction, lot, ticket, target, risk_percent, strategy_id, confidence_score, reason. Allowed actions: close_all, close_position,
manual_order, pause, resume, mute, unmute, positions, account, risk, performance, analyze, chart,
price_alert, set_risk, enable_strategy, disable_strategy, none. Preserve explicit symbols, directions, lot sizes,
tickets, targets, percentages, strategy IDs, and timeframes.
Use action none when intent is unclear. State-changing directives will be independently validated and require
operator confirmation; never claim an action has completed."""


_CONTROL_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string"},
        "symbol": {"type": ["string", "null"]},
        "timeframe": {"type": ["string", "null"]},
        "direction": {"type": ["string", "null"]},
        "lot": {"type": ["number", "string", "null"]},
        "ticket": {"type": ["string", "number", "null"]},
        "target": {"type": ["number", "string", "null"]},
        "risk_percent": {"type": ["number", "string", "null"]},
        "strategy_id": {"type": ["string", "null"]},
        "confidence_score": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["action", "confidence_score", "reason"],
    "additionalProperties": False,
}
