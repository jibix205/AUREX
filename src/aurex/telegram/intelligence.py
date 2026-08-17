"""Deterministic local AUREX intent, entity, retrieval, and response routing."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, ClassVar

from aurex.aic.memory import MemoryQuery
from aurex.market.models import Timeframe
from aurex.telegram.guide import telegram_guide
from aurex.telegram.state import TelegramStateRepository
from aurex.telegram.ui import (
    analysis_menu,
    assistant_menu,
    chart_menu,
    chart_timeframe_menu,
    confirmation_menu,
    main_menu,
    portfolio_menu,
    position_menu,
    reports_menu,
    settings_menu,
    trading_menu,
)

UNAVAILABLE = "<b>Information unavailable</b>\n\nInformation is not currently available."


@dataclass(frozen=True)
class ExtractedEntities:
    symbol: str | None = None
    timeframe: str | None = None
    period: str | None = None
    session: str | None = None
    outcome: str | None = None
    trade_id: str | None = None
    mode: str | None = None
    direction: str | None = None
    target_price: Decimal | None = None
    lot_multiplier: Decimal | None = None
    requested_lot: Decimal | None = None
    risk_percent: Decimal | None = None
    strategy_id: str | None = None


@dataclass(frozen=True)
class IntentMatch:
    name: str
    confidence: float
    entities: ExtractedEntities
    ambiguous: bool = False


@dataclass
class AssistantResponse:
    text: str
    intent: str
    page: str = "assistant"
    markup: dict[str, object] | None = None
    media: Path | None = None


class AurexEntityExtractor:
    SYMBOLS: ClassVar[dict[str, str]] = {
        "gold": "XAUUSDC", "xau": "XAUUSDC", "xauusd": "XAUUSDC",
        "xauusdc": "XAUUSDC", "xauusdm": "XAUUSDC",
        "bitcoin": "BTCUSDC", "btc": "BTCUSDC", "btcusd": "BTCUSDC",
        "btcusdc": "BTCUSDC", "btcusdm": "BTCUSDC",
        "ethereum": "ETHUSD", "eth": "ETHUSD", "ethusd": "ETHUSD",
        "solana": "SOLUSD", "sol": "SOLUSD", "solusd": "SOLUSD",
        "ripple": "XRPUSD", "xrp": "XRPUSD", "xrpusd": "XRPUSD",
        "dogecoin": "DOGEUSD", "doge": "DOGEUSD", "dogeusd": "DOGEUSD",
        "cardano": "ADAUSD", "ada": "ADAUSD", "adausd": "ADAUSD",
        "binance coin": "BNBUSD", "bnb": "BNBUSD", "bnbusd": "BNBUSD",
        "litecoin": "LTCUSD", "ltc": "LTCUSD", "ltcusd": "LTCUSD",
        "chainlink": "LINKUSD", "link": "LINKUSD", "linkusd": "LINKUSD",
        "aave": "AAVEUSD", "aaveusd": "AAVEUSD", "ethbtc": "ETHBTC",
        "bitcoin jpy": "BTCJPY", "btcjpy": "BTCJPY",
    }
    TIMEFRAMES: ClassVar[dict[str, str]] = {
        "one minute": "M1", "1 minute": "M1", "m1": "M1",
        "five minutes": "M5", "5 minutes": "M5", "m5": "M5",
        "5 minute": "M5", "5 min": "M5", "5m": "M5",
        "fifteen minutes": "M15", "15 minutes": "M15", "m15": "M15",
        "15 minute": "M15", "15 min": "M15", "15m": "M15",
        "thirty minutes": "M30", "30 minutes": "M30", "m30": "M30",
        "30 minute": "M30", "30 min": "M30", "30m": "M30",
        "hourly": "H1", "one hour": "H1", "1 hour": "H1", "h1": "H1",
        "1h": "H1",
        "four hours": "H4", "4 hours": "H4", "h4": "H4",
        "4h": "H4",
        "daily": "D1", "one day": "D1", "d1": "D1",
        "1d": "D1",
    }

    def extract(self, text: str) -> ExtractedEntities:
        raw = text.lower()
        normalized = normalize(text)
        symbol = next((value for alias, value in self.SYMBOLS.items() if word_match(normalized, alias)), None)
        if symbol is None:
            pair = re.search(r"\b([a-z0-9]{2,10})(?:\s*)(usdt|usdc|usd|btc|jpy|aud|xau)\b", normalized)
            if pair:
                symbol = f"{pair.group(1)}{pair.group(2)}".upper()
        if symbol is None:
            named = re.search(
                r"(?:analy[sz]e|price\s+of|chart|buy|sell|when)\s+(?:the\s+)?([a-z0-9]{2,12})\b",
                normalized,
            )
            if named and named.group(1) not in {"this", "crypto", "coin", "market", "a", "the"}:
                symbol = named.group(1).upper()
        timeframe = next((value for alias, value in self.TIMEFRAMES.items() if word_match(normalized, alias)), None)
        period = next((value for alias, value in {
            "today": "daily", "yesterday": "yesterday", "this week": "weekly",
            "week": "weekly", "this month": "monthly", "month": "monthly",
        }.items() if word_match(normalized, alias)), None)
        session = next((value for alias, value in {
            "london": "london", "new york": "new_york", "asian": "asian",
            "asia": "asian",
        }.items() if word_match(normalized, alias)), None)
        outcome = "loss" if any(word_match(normalized, x) for x in ("loss", "losing", "loser")) else None
        if any(word_match(normalized, x) for x in ("win", "winning", "winner")):
            outcome = "win"
        trade = re.search(r"(?:trade|ticket|position|order)\s*#?\s*(\d{5,})", normalized)
        mode = "live" if word_match(normalized, "live") else "demo" if word_match(normalized, "demo") else None
        direction = "buy" if word_match(normalized, "buy") else "sell" if word_match(normalized, "sell") else None
        target = None
        target_match = re.search(r"(?:at|to|hits?|reaches?|gets?\s+(?:to|ti))\s*\$?([0-9][0-9,.]*)", raw)
        if target_match:
            try:
                target = Decimal(target_match.group(1).replace(",", ""))
            except InvalidOperation:
                target = None
        multiplier = None
        if any(word_match(normalized, item) for item in ("twice", "double")):
            multiplier = Decimal("2")
        else:
            multiple = re.search(r"\b([0-9]+(?:\.[0-9]+)?)\s*x\b", normalized)
            if multiple:
                multiplier = Decimal(multiple.group(1))
        requested_lot = None
        lot_match = re.search(r"\b([0-9]+(?:\.[0-9]+)?)\s*lots?\b", raw)
        if lot_match:
            try:
                requested_lot = Decimal(lot_match.group(1))
            except InvalidOperation:
                requested_lot = None
        risk_percent = None
        risk_match = re.search(
            r"(?:risk(?:\s+per\s+trade)?(?:\s+(?:to|at|is))?|set\s+risk(?:\s+per\s+trade)?\s+to)\s*([0-9]+(?:\.[0-9]+)?)\s*%",
            raw,
        )
        if risk_match:
            try:
                risk_percent = Decimal(risk_match.group(1))
            except InvalidOperation:
                risk_percent = None
        strategy_id = None
        strategy_match = re.search(
            r"\b(?:enable|disable)\s+(?:the\s+)?(?:strategy\s+)?([a-z0-9][a-z0-9_-]{1,80})\b",
            raw,
        )
        if strategy_match:
            strategy_id = strategy_match.group(1)
        return ExtractedEntities(
            symbol, timeframe, period, session, outcome, trade.group(1) if trade else None,
            mode, direction, target, multiplier, requested_lot, risk_percent, strategy_id,
        )


class AurexIntentRouter:
    """Layered exact, regex, typo-tolerant, and clarification router."""

    PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("greeting", ("hello", "hi", "hey", "how are you", "good morning", "good afternoon", "good evening")),
        ("dashboard", ("dashboard", "show me the dashboard", "home")),
        ("trading_desk", ("trading", "trading desk", "trading menu")),
        ("portfolio_desk", ("portfolio", "portfolio desk", "portfolio menu")),
        ("analysis_desk", ("analysis", "analysis desk", "analysis menu")),
        ("reports_desk", ("reports", "reports desk", "reports menu")),
        ("settings_desk", ("settings", "settings menu")),
        ("charts_desk", ("charts", "charts menu")),
        ("capabilities", ("what can you do", "help", "commands", "guide", "how to use aurex", "how do i use aurex")),
        ("status", ("what is happening", "how is aurex", "are you online", "system status")),
        ("health", ("system healthy", "health", "is aurex healthy")),
        ("errors", ("what errors", "show errors", "latest error")),
        ("account", ("mt5", "mt5 connected", "balance", "show my balance", "equity", "my equity", "margin", "my margin", "account", "which account", "broker", "broker information", "demo or live")),
        ("positions", ("open trades", "open positions", "any positions", "current trades")),
        ("orders", ("pending orders", "show orders", "open orders")),
        ("last_trade", ("last trade", "latest trade", "current trade")),
        ("today_trades", ("today s trade", "todays trade", "today trade", "today trades", "trades today", "today s trades")),
        ("explain_trade", ("why did you enter", "why did you sell", "why did you buy", "explain trade", "why")),
        ("rejection", ("order rejected", "broker reject", "risk reject", "why was my last order rejected")),
        ("performance", ("today performance", "how much did i make", "winners", "losses", "performance")),
        ("crypto_price", ("crypto price", "coin price", "current price", "price of", "how much is")),
        ("analyze", ("analyze", "how is gold", "how is btc", "market analysis")),
        ("trend", ("what is the trend", "show trend")),
        ("confidence", ("your confidence", "what was the confidence", "confidence")),
        ("chart", ("show chart", "chart gold", "chart btc", "gold chart", "bitcoin chart", "btc chart", "annotated chart", "show the chart")),
        ("structure", ("show liquidity", "bos", "choch", "order block", "explain this chart")),
        ("pattern", ("what pattern", "patterns", "pattern did you find")),
        ("memory", ("search memory", "memory for", "losing london trades")),
        ("learning", ("what did you learn", "learned today")),
        ("best_strategy", ("strategy performing best", "best strategy")),
        ("worst_pattern", ("pattern loses most", "worst pattern")),
        ("replay", ("replay last trade", "replay it", "trade replay")),
        ("compare", ("compare gold and bitcoin", "compare gold and btc")),
        ("risk", ("current risk", "risk per trade", "max risk per trade", "maximum risk per trade", "how much am i risking", "daily drawdown", "maximum position size", "safe to trade")),
        ("activity", ("recent activity", "show activity")),
        ("action_pause", ("pause trading", "stop trading")),
        ("action_resume", ("resume trading", "start trading")),
        ("action_restart", ("restart scheduler", "restart runtime")),
        ("action_mute", ("mute alerts", "stop alerts")),
        ("action_unmute", ("unmute alerts", "start alerts")),
        ("action_trade_alerts", ("trade notifications on", "turn trade alerts on")),
        ("action_price_alert", ("alert me when", "notify me when", "tell me when", "price alert")),
        ("action_logout", ("log out of mt5", "logout mt5")),
        ("action_close_all", ("close all active trades", "close all trades", "close every position", "close all positions")),
        ("action_close", ("close the gold trade", "close the bitcoin trade", "close position")),
        ("action_manual_order", ("buy gold", "sell gold", "buy bitcoin", "sell bitcoin")),
    )

    def __init__(self, extractor: AurexEntityExtractor | None = None) -> None:
        self.extractor = extractor or AurexEntityExtractor()

    def match(self, text: str, previous_intent: str | None = None) -> IntentMatch:
        normalized = normalize(text)
        entities = self.extractor.extract(text)
        if entities.risk_percent is not None and any(
            word_match(normalized, word) for word in ("set", "change", "update", "make", "use")
        ):
            return IntentMatch("action_set_risk", 1.0, entities)
        if entities.strategy_id:
            if word_match(normalized, "enable"):
                return IntentMatch("action_enable_strategy", 1.0, entities)
            if word_match(normalized, "disable"):
                return IntentMatch("action_disable_strategy", 1.0, entities)
        if any(
            word_match(normalized, phrase)
            for phrase in ("close all active trades", "close all trades", "close every position", "close all positions")
        ) or (normalized in {"close", "close them", "close all"} and previous_intent == "positions"):
            return IntentMatch("action_close_all", 1.0, entities)
        if (
            any(word_match(normalized, phrase) for phrase in ("open trades", "active trades", "actual trades", "open positions"))
            or (word_match(normalized, "trades") and any(word_match(normalized, item) for item in ("active", "actual", "open")))
        ):
            return IntentMatch("positions", 1.0, entities)
        if entities.symbol and entities.target_price is not None and any(
            word_match(normalized, item) for item in ("alert", "notify", "tell me")
        ):
            return IntentMatch("action_price_alert", 1.0, entities)
        if word_match(normalized, "chart") and (entities.symbol or entities.timeframe):
            return IntentMatch("chart", 0.99, entities)
        if normalized in {"confirm", "yes confirm", "proceed"}:
            return IntentMatch("confirm", 1.0, entities)
        if normalized in {"cancel", "no", "never mind", "nevermind"}:
            return IntentMatch("cancel", 1.0, entities)
        if (
            entities.symbol
            and entities.direction
            and (
                entities.lot_multiplier is not None
                or entities.requested_lot is not None
                or any(word_match(normalized, token) for token in ("place", "open", "execute", "order", "trade"))
            )
        ):
            return IntentMatch("action_manual_order", 0.99, entities)
        if normalized in {"show the chart", "what was the confidence", "replay it", "explain it", "why"}:
            names = {"show the chart": "chart", "what was the confidence": "confidence", "replay it": "replay", "explain it": "explain_trade", "why": "explain_trade"}
            return IntentMatch(names[normalized], 0.99, entities)
        candidates: list[tuple[float, str]] = []
        for name, phrases in self.PATTERNS:
            for phrase in phrases:
                phrase_matches = word_match(normalized, phrase) if name == "greeting" else phrase in normalized
                if phrase_matches:
                    candidates.append((0.98 if normalized == phrase else 0.92, name))
                else:
                    if name == "greeting":
                        continue
                    ratio = SequenceMatcher(None, normalized, phrase).ratio()
                    if ratio >= 0.76:
                        candidates.append((ratio, name))
        if not candidates:
            if entities.symbol and any(token in normalized for token in ("analysis", "look", "market")):
                return IntentMatch("analyze", 0.72, entities)
            return IntentMatch("unknown", 0.0, entities, True)
        candidates.sort(reverse=True)
        score, name = candidates[0]
        ambiguous = len(candidates) > 1 and candidates[1][1] != name and score - candidates[1][0] < 0.03
        return IntentMatch(name, score, entities, ambiguous)


class AurexServiceAdapter:
    """Read-only facade over public AUREX services plus confirmed control callbacks."""

    def __init__(self, *, providers, broker=None, profile_provider=None, aic=None, root=None, actions=None, crypto_analyzer=None):
        self.providers = dict(providers)
        self.broker = broker
        self.profile_provider = profile_provider
        self.aic = aic
        self.root = Path(root) if root else None
        self.actions = dict(actions or {})
        self.crypto_analyzer = crypto_analyzer

    async def snapshot(self, name: str):
        provider = self.providers.get(name)
        if provider is None:
            return None
        value = provider()
        return await value if hasattr(value, "__await__") else value

    async def positions(self):
        if self.broker is None or self.profile_provider is None:
            return None
        profile = self.profile_provider()
        return await self.broker.positions(profile.account_id)

    async def orders(self):
        if self.broker is None or self.profile_provider is None:
            return None
        profile = self.profile_provider()
        return await self.broker.orders(profile.account_id)

    def records(self, entities: ExtractedEntities, limit: int = 10):
        if self.aic is None:
            return ()
        account = self.profile_provider().account_id if self.profile_provider else None
        return self.aic.memory.search(MemoryQuery(
            account_id=account, symbol=entities.symbol, outcome=entities.outcome,
            session=entities.session, limit=limit,
        ))

    def record(self, trade_id: str | None = None, symbol: str | None = None):
        records = self.records(ExtractedEntities(symbol=symbol), 100)
        if trade_id:
            return next((item for item in records if item.trade_id == trade_id), None)
        return records[0] if records else None

    async def analyze(self, symbol: str, timeframe: str):
        if self.aic is None:
            return None
        return await self.aic.analyze_market(symbol, Timeframe(timeframe))

    async def crypto_analysis(self, symbol: str, timeframe: str):
        if self.crypto_analyzer is None:
            return None
        return await self.crypto_analyzer.analyze(symbol, timeframe)

    def report(self, period: str):
        if self.aic is None:
            return None
        account = self.profile_provider().account_id if self.profile_provider else None
        return self.aic.reports.generate(period, account)

    def patterns(self):
        if self.aic is None:
            return ()
        account = self.profile_provider().account_id if self.profile_provider else None
        return self.aic.patterns.statistics(account)

    def replay(self, record):
        return self.aic.replay.build(record) if self.aic and record else None

    def latest_chart(self, record=None):
        if record:
            paths = (*record.chart_during, *record.chart_after, *record.chart_before)
            existing = next((path for path in paths if Path(path).is_file()), None)
            if existing:
                return Path(existing)
        if self.aic:
            paths = self.aic.memory.screenshots(record.trade_id if record else None)
            return max(paths, key=lambda path: path.stat().st_mtime) if paths else None
        return None

    async def rejection(self):
        if self.root is None:
            return None
        import sqlite3
        database = self.root / "data" / "database" / "aurex.db"
        if not database.exists():
            return None
        with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=2) as connection:
            row = connection.execute(
                "select observed_at,payload_json from knowledge_records "
                "where category in ('risk_decision','execution_history') order by record_id desc limit 50"
            ).fetchall()
        for observed_at, payload_json in row:
            payload = json.loads(payload_json)
            decision = payload.get("decision", {})
            reasons = decision.get("rejection_reasons") or ()
            result = payload.get("result", {})
            if reasons or str(result.get("status")) == "rejected":
                reason = ", ".join(str(item).replace("_", " ") for item in reasons)
                reason = reason or result.get("explanation") or result.get("broker_response", {}).get("message")
                return {"Time": observed_at, "Reason": reason or "Broker did not provide a reason"}
        return None

    async def execute(self, action: str, payload: dict[str, str]):
        callback = self.actions.get(action)
        if callback is None:
            return "Information is not currently available."
        value = callback(payload)
        return await value if hasattr(value, "__await__") else value


class AurexResponseComposer:
    @staticmethod
    def mapping(title: str, values: Any) -> str:
        if not values:
            return UNAVAILABLE
        if not isinstance(values, dict):
            return f"<b>{html.escape(title)}</b>\n\n{html.escape(str(values))}"
        lines = [f"<b>{html.escape(title)}</b>", ""]
        for key, value in values.items():
            lines.append(f"<b>{html.escape(str(key))}:</b> {html.escape(str(value))}")
        return "\n".join(lines)

    @staticmethod
    def record(title: str, record) -> str:
        if record is None:
            return UNAVAILABLE
        evidence = [line.strip() for line in str(record.ai_explanation).splitlines() if line.strip()][:6]
        lines = [
            f"<b>{html.escape(title)}</b>", "",
            f"<b>Trade:</b> #{html.escape(record.trade_id)}",
            f"<b>Market:</b> {html.escape(record.symbol)} {html.escape(record.timeframe.value)}",
            f"<b>Direction:</b> {html.escape(record.direction.upper())}",
            f"<b>Strategy:</b> {html.escape(record.strategy.replace('_', ' ').title())}",
            f"<b>Confidence:</b> {record.confidence:.0f}%",
            f"<b>Entry:</b> {html.escape(str(record.entry))}",
            f"<b>Outcome:</b> {html.escape(record.outcome.title())} | P/L {html.escape(str(record.profit))}",
        ]
        if evidence:
            lines.extend(("", "<b>Evidence</b>", *(f"• {html.escape(item)}" for item in evidence)))
        return "\n".join(lines)


class AurexConversationAssistant:
    def __init__(self, router, services, states: TelegramStateRepository, dashboard=None, ai_layer=None, audit=None):
        self.router = router
        self.services = services
        self.states = states
        self.dashboard = dashboard
        self.ai_layer = ai_layer
        self.audit = audit
        self.composer = AurexResponseComposer()

    async def respond(self, chat_id: str, text: str, *, authorized_admin: bool = False) -> AssistantResponse:
        state = self.states.get(chat_id)
        previous_intent = state.last_intent
        match = self.router.match(text, previous_intent)
        if match.name == "unknown" and self.ai_layer is not None:
            context = (
                f"previous_intent={previous_intent or 'none'}; "
                f"selected_symbol={state.selected_symbol or 'none'}; "
                f"selected_timeframe={state.selected_timeframe or 'none'}; "
                f"last_trade={state.last_referenced_trade or 'none'}"
            )
            directive = await self.ai_layer.plan_control(text, context)
            if directive is not None:
                planned = self.router.match(directive.command, previous_intent)
                if planned.name != "unknown":
                    match = planned
                    if self.audit:
                        self.audit.record(
                            chat_id,
                            "translated",
                            match.name,
                            source="gemini",
                            request=text,
                            detail={"command": directive.command, "confidence": directive.confidence_score},
                        )
        entities = self._resolve(match.entities, state)
        state.last_intent = match.name
        if entities.symbol: state.selected_symbol = entities.symbol
        if entities.timeframe: state.selected_timeframe = entities.timeframe
        if entities.trade_id: state.last_referenced_trade = entities.trade_id
        self.states.save(state)
        if match.name == "unknown" and self.ai_layer is not None:
            response = await self.ai_layer.answer(text, entities=entities)
            return AssistantResponse(response, "generative_intelligence", markup=main_menu())
        if match.ambiguous or match.name == "unknown":
            return AssistantResponse(
                "<b>Let me narrow that down</b>\n\nChoose a desk below, or ask about a market, trade, account, risk decision, or report.",
                "clarification", markup=assistant_menu(("Trading", "menu:trading"), ("Analysis", "menu:analysis"), ("Account", "mt5"), ("Reports", "menu:reports")),
            )
        if match.name == "confirm":
            return await self._confirm(chat_id, state, authorized_admin)
        if match.name == "cancel":
            state.context.pop("pending_action", None); self.states.save(state)
            return AssistantResponse("<b>Action cancelled</b>\n\nNo system state was changed.", "cancel", markup=main_menu())
        if match.name.startswith("action_"):
            if self.audit:
                self.audit.record(chat_id, "requested", match.name, source="telegram", request=text)
            if match.name == "action_price_alert":
                if entities.symbol is None or entities.target_price is None:
                    return AssistantResponse(
                        "<b>Price alert needs a market and target</b>\n\n"
                        "Example: <code>Alert me when Bitcoin reaches 63900</code>.",
                        "clarification",
                        markup=main_menu(),
                    )
                result = await self.services.execute(
                    "price_alert",
                    {"chat_id": chat_id, "symbol": entities.symbol, "target": str(entities.target_price)},
                )
                return AssistantResponse(
                    f"<b>AUREX | Price Alert</b>\n\n{html.escape(str(result))}",
                    match.name,
                    markup=main_menu(),
                )
            return await self._stage_action(state, match.name.removeprefix("action_"), entities, authorized_admin)
        return await self._read(chat_id, match.name, entities, state)

    async def respond_image(self, chat_id: str, image_path: Path, caption: str = "") -> AssistantResponse:
        """Analyze an uploaded chart without granting the provider any trading authority."""
        if self.ai_layer is None:
            return AssistantResponse(
                "<b>AUREX | Image analysis unavailable</b>\n\nThe intelligence provider is not configured.",
                "image_analysis",
                markup=main_menu(),
            )
        question = caption.strip() or "Analyze this trading chart using the AUREX framework."
        state = self.states.get(chat_id)
        entities = self._resolve(self.router.extractor.extract(question), state)
        response = await self.ai_layer.answer(question, entities=entities, image_path=image_path)
        return AssistantResponse(response, "image_analysis", markup=analysis_menu())

    async def _read(self, chat_id, intent, entities, state):
        if intent == "greeting":
            runtime = await self.services.snapshot("runtime")
            status = runtime.get("Runtime") if isinstance(runtime, dict) else None
            status = status or (runtime.get("Status") if isinstance(runtime, dict) else None) or "Online"
            text = (
                "<b>AUREX Assistant</b>\n\n"
                f"I am {html.escape(str(status).lower())} and ready. "
                "Ask me about open trades, Gold or Bitcoin analysis, risk, performance, or recent learning."
            )
            return AssistantResponse(
                text,
                intent,
                markup=assistant_menu(("Open Trades", "positions"), ("Analyze Gold", "analyze:XAUUSDC:H1"), ("Today's Performance", "report:daily"), ("System Health", "health")),
            )
        if intent == "dashboard":
            return AssistantResponse(self.composer.mapping("AUREX | Dashboard", await self.services.snapshot("dashboard")), intent, "dashboard", main_menu())
        desks = {
            "trading_desk": ("Trading", trading_menu()),
            "portfolio_desk": ("Portfolio", portfolio_menu()),
            "analysis_desk": ("Analysis", analysis_menu()),
            "reports_desk": ("Reports", reports_menu()),
            "settings_desk": ("Settings", settings_menu()),
            "charts_desk": ("Charts", chart_menu()),
        }
        if intent in desks:
            title, markup = desks[intent]
            return AssistantResponse(
                f"<b>AUREX | {title}</b>\n\nSelect a service below.", intent, markup=markup
            )
        if intent == "capabilities":
            return AssistantResponse(telegram_guide(), intent, markup=main_menu())
        if intent in {"status", "health", "errors", "risk"}:
            name = {"status": "runtime", "health": "health", "errors": "errors", "risk": "risk"}[intent]
            return AssistantResponse(self.composer.mapping(f"AUREX | {intent.title()}", await self.services.snapshot(name)), intent, markup=main_menu())
        if intent == "account":
            return AssistantResponse(self.composer.mapping("AUREX | MT5 Account", await self.services.snapshot("mt5")), intent, markup=main_menu())
        if intent in {"positions", "orders"}:
            items = await (self.services.positions() if intent == "positions" else self.services.orders())
            if intent == "positions" and items:
                markup = position_menu(items)
            else:
                markup = assistant_menu(("Trading", "menu:trading"))
            return AssistantResponse(self._items(intent.title(), items), intent, markup=markup)
        if intent == "today_trades":
            records = tuple(
                item
                for item in self.services.records(entities, 100)
                if item.opened_at.astimezone(UTC).date() == datetime.now(UTC).date()
            )
            if not records:
                text = "<b>AUREX | Today's Trades</b>\n\nNo AUREX trades are recorded for today."
            else:
                text = self._records("AUREX | Today's Trades", records)
            return AssistantResponse(
                text,
                intent,
                markup=assistant_menu(("Open Trades", "positions"), ("Today's Performance", "report:daily"), ("Replay Last", "assistant:replay")),
            )
        if intent in {"last_trade", "explain_trade", "confidence", "structure", "pattern"}:
            record = self.services.record(state.last_referenced_trade, entities.symbol)
            if record: state.last_referenced_trade = record.trade_id; self.states.save(state)
            title = "Why AUREX Entered" if intent == "explain_trade" else f"AUREX | {intent.replace('_', ' ').title()}"
            return AssistantResponse(self.composer.record(title, record), intent, markup=assistant_menu(("Chart", "assistant:chart"), ("Replay", "assistant:replay")))
        if intent in {"analyze", "trend", "crypto_price"}:
            if not entities.symbol:
                return AssistantResponse("<b>Which market?</b>\n\nChoose Gold or Bitcoin.", "clarification", markup=assistant_menu(("Gold H1", "analyze:XAUUSDC:H1"), ("Bitcoin H1", "analyze:BTCUSDC:H1")))
            if entities.symbol != "XAUUSDC" and self.services.crypto_analyzer is not None:
                try:
                    crypto = await self.services.crypto_analysis(
                        entities.symbol, entities.timeframe or "M15"
                    )
                except (ConnectionError, KeyError, LookupError, RuntimeError, ValueError) as error:
                    return AssistantResponse(
                        f"<b>AUREX | Crypto Analysis Unavailable</b>\n\n{html.escape(str(error))}",
                        intent,
                        markup=analysis_menu(),
                    )
                return AssistantResponse(
                    self._crypto(crypto), intent, markup=analysis_menu()
                )
            result = await self.services.analyze(entities.symbol, entities.timeframe or "H1")
            if result is None: return AssistantResponse(UNAVAILABLE, intent, markup=main_menu())
            analysis, vision, artifact = result
            state.context.update({"analysis_id": analysis.analysis_id, "chart": str(vision.annotated_path or artifact.path)})
            self.states.save(state)
            text = self.composer.mapping("AUREX | Market Analysis", {
                "Market": f"{entities.symbol} {entities.timeframe or 'H1'}", "Bias": analysis.market_bias,
                "Confidence": f"{analysis.confidence_score:.0f}%", "Trend Strength": f"{analysis.trend_strength:.0f}%",
                "Structure": ", ".join(analysis.institutional_structure) or "No confirmed institutional structure",
            })
            return AssistantResponse(text, intent, markup=assistant_menu(("Show Chart", "assistant:chart"), ("Why?", "assistant:explain")))
        if intent == "chart":
            requested_symbol = entities.symbol or state.selected_symbol
            requested_timeframe = entities.timeframe
            if entities.symbol or entities.timeframe:
                if not requested_symbol:
                    return AssistantResponse(
                        "<b>Which market?</b>\n\nChoose Gold or Bitcoin for the requested timeframe.",
                        "clarification",
                        markup=chart_menu(),
                    )
                requested_timeframe = requested_timeframe or state.selected_timeframe or "H1"
                result = await self.services.analyze(requested_symbol, requested_timeframe)
                if result is None:
                    return AssistantResponse(UNAVAILABLE, intent, markup=chart_menu())
                analysis, vision, artifact = result
                path = Path(vision.annotated_path or artifact.path)
                state.selected_symbol = requested_symbol
                state.selected_timeframe = requested_timeframe
                state.context.update({"analysis_id": analysis.analysis_id, "chart": str(path)})
                self.states.save(state)
                return AssistantResponse(
                    self.composer.mapping(
                        "AUREX | Requested Chart",
                        {
                            "Market": f"{requested_symbol} {requested_timeframe}",
                            "Bias": analysis.market_bias,
                            "Confidence": f"{analysis.confidence_score:.0f}%",
                        },
                    ),
                    intent,
                    markup=chart_timeframe_menu(requested_symbol),
                    media=path if path.is_file() else None,
                )
            path = Path(state.context["chart"]) if state.context.get("chart") else self.services.latest_chart(self.services.record(state.last_referenced_trade, entities.symbol))
            if not path or not path.is_file(): return AssistantResponse(UNAVAILABLE, intent, markup=main_menu())
            return AssistantResponse("<b>AUREX | Requested Chart</b>\n\nChart delivered on request.", intent, markup=main_menu(), media=path)
        if intent == "memory":
            return AssistantResponse(self._records("AUREX | Memory", self.services.records(entities)), intent, markup=main_menu())
        if intent in {"performance", "learning"}:
            report = self.services.report(entities.period or "daily")
            return AssistantResponse(self._report(report, "What AUREX Learned" if intent == "learning" else "AUREX | Performance"), intent, markup=main_menu())
        if intent in {"best_strategy", "worst_pattern"}:
            rows = self.services.patterns()
            if not rows: return AssistantResponse(UNAVAILABLE, intent, markup=main_menu())
            selected = max(rows, key=lambda x: x.net_profit) if intent == "best_strategy" else min(rows, key=lambda x: x.net_profit)
            return AssistantResponse(self.composer.mapping("AUREX | Pattern Evidence", {"Pattern": selected.pattern.value.replace('_', ' ').title(), "Trades": selected.trades, "Win Rate": f"{selected.win_rate:.0%}", "Net P/L": selected.net_profit}), intent, markup=main_menu())
        if intent == "replay":
            record = self.services.record(entities.trade_id, entities.symbol)
            if record:
                state.last_referenced_trade = record.trade_id
                self.states.save(state)
            replay = self.services.replay(record)
            if replay is None: return AssistantResponse(UNAVAILABLE, intent, markup=main_menu())
            lines = ["<b>AUREX | Trade Replay</b>", ""] + [f"<b>{event.title}</b>\n{html.escape(', '.join(f'{k}: {v}' for k,v in event.details.items()))}" for event in replay.timeline]
            return AssistantResponse("\n\n".join(lines), intent, markup=main_menu())
        if intent == "rejection":
            rejection = await self.services.rejection()
            text = self.composer.mapping("AUREX | Latest Rejection", rejection)
            if rejection: text += "\n\n<b>Next step:</b> Review the named risk or broker constraint before changing any setting."
            return AssistantResponse(text, intent, markup=assistant_menu(("Risk", "risk"), ("Trading", "menu:trading")))
        if intent == "compare":
            gold = self.services.records(ExtractedEntities(symbol="XAUUSDC"), 100)
            btc = self.services.records(ExtractedEntities(symbol="BTCUSDC"), 100)
            return AssistantResponse(self.composer.mapping("AUREX | Market Comparison", {"Gold": self._summary(gold), "Bitcoin": self._summary(btc)}), intent, markup=main_menu())
        if intent == "activity" and self.dashboard:
            return AssistantResponse(self.dashboard.activity_card(chat_id), intent, markup=main_menu())
        return AssistantResponse(UNAVAILABLE, intent, markup=main_menu())

    async def _stage_action(self, state, action, entities, authorized):
        if not authorized:
            return AssistantResponse("<b>Authorization required</b>\n\nThis action is restricted to an authorized administrator.", action, markup=main_menu())
        payload = {
            key: str(value) if isinstance(value, Decimal) else value
            for key, value in entities.__dict__.items()
            if value is not None
        }
        profile = self.services.profile_provider() if self.services.profile_provider else None
        live = bool(profile and profile.runtime_mode == "live")
        details = []
        if action == "close":
            positions = await self.services.positions() or []
            matching = [item for item in positions if self._same_symbol(item.get("symbol"), entities.symbol)]
            if len(matching) != 1:
                return AssistantResponse(
                    "<b>Select one position</b>\n\nI need one exact open-position ticket before preparing a close action.",
                    action, markup=assistant_menu(("Open Positions", "positions")),
                )
            position = matching[0]
            payload.update({"ticket": str(position.get("ticket") or position.get("position_id")), "volume": str(position.get("volume") or ""), "entry": str(position.get("price_open") or ""), "sl": str(position.get("sl") or ""), "tp": str(position.get("tp") or "")})
            details = [f"<b>Ticket:</b> #{html.escape(payload['ticket'])}", f"<b>Symbol:</b> {html.escape(str(position.get('symbol') or entities.symbol))}", f"<b>Volume:</b> {html.escape(payload['volume'])}", f"<b>Entry:</b> {html.escape(payload['entry'] or 'Unavailable')}", f"<b>SL / TP:</b> {html.escape(payload['sl'] or '-')} / {html.escape(payload['tp'] or '-')}"]
        elif action == "manual_order":
            risk = getattr(profile, "risk_policy", None)
            prepared = await self.services.execute("prepare_manual_order", payload)
            if not isinstance(prepared, dict) or not prepared.get("prepared"):
                reason = prepared.get("reason") if isinstance(prepared, dict) else prepared
                return AssistantResponse(
                    "<b>Order could not be prepared</b>\n\n"
                    f"{html.escape(str(reason or 'Current market evidence is unavailable.'))}\n\n"
                    "No order was submitted.",
                    action,
                    markup=assistant_menu(("Analyze Market", f"analyze:{entities.symbol or 'XAUUSDC'}:{entities.timeframe or 'M5'}")),
                )
            payload.update({key: str(value) for key, value in prepared.items() if value is not None})
            details = [
                f"<b>Symbol:</b> {html.escape(payload['symbol'])}",
                f"<b>Direction:</b> {html.escape(payload['direction'].upper())}",
                f"<b>Timeframe:</b> {html.escape(payload['timeframe'])}",
                f"<b>Volume mode:</b> {html.escape(payload['volume'])}",
                f"<b>Entry reference:</b> {html.escape(payload['entry'])}",
                f"<b>Stop loss:</b> {html.escape(payload['stop_loss'])}",
                f"<b>Take profit:</b> {html.escape(payload['take_profit'])}",
                f"<b>Configured max risk:</b> {html.escape(str(getattr(risk, 'risk_per_trade_percent', 'Unavailable')))}%",
            ]
        elif action == "close_all":
            positions = await self.services.positions() or []
            if not positions:
                return AssistantResponse(
                    "<b>No open positions</b>\n\nLive MT5 reports nothing to close.",
                    action,
                    markup=main_menu(),
                )
            payload["tickets"] = [
                str(position.get("ticket") or position.get("position_id")) for position in positions
            ]
            details = [f"<b>Positions:</b> {len(positions)}", "<b>Scope:</b> All currently open MT5 positions"]
            details.extend(
                f"<b>#{html.escape(str(position.get('ticket') or position.get('position_id')))}</b> "
                f"{html.escape(str(position.get('symbol') or 'Unknown'))} | "
                f"{html.escape(str(position.get('volume') or '-'))} lot"
                for position in positions[:10]
            )
        elif action == "set_risk":
            requested = entities.risk_percent
            if requested is None:
                return AssistantResponse(
                    "<b>Risk value required</b>\n\nExample: <code>Set risk per trade to 1%</code>.",
                    action,
                    markup=main_menu(),
                )
            if requested < Decimal("0.01") or requested > Decimal("5"):
                return AssistantResponse(
                    "<b>Risk change rejected</b>\n\nRisk per trade must be between 0.01% and 5%.",
                    action,
                    markup=main_menu(),
                )
            current = getattr(getattr(profile, "risk_policy", None), "risk_per_trade_percent", None)
            payload["risk_percent"] = str(requested)
            details = [
                f"<b>Current risk:</b> {html.escape(str(current if current is not None else 'Unavailable'))}%",
                f"<b>Requested risk:</b> {html.escape(str(requested))}%",
                "<b>Scope:</b> Future order evaluations",
            ]
        elif action in {"enable_strategy", "disable_strategy"}:
            prepared = await self.services.execute(
                "prepare_strategy", {"strategy_id": entities.strategy_id, "action": action}
            )
            if not isinstance(prepared, dict) or not prepared.get("prepared"):
                reason = prepared.get("reason") if isinstance(prepared, dict) else prepared
                return AssistantResponse(
                    f"<b>Strategy change rejected</b>\n\n{html.escape(str(reason or 'Strategy unavailable.'))}",
                    action,
                    markup=main_menu(),
                )
            payload.update({key: value for key, value in prepared.items() if key != "prepared"})
            details = [
                f"<b>Strategy:</b> {html.escape(str(payload['strategy_id']))}",
                f"<b>Requested state:</b> {html.escape('Enabled' if action == 'enable_strategy' else 'Disabled')}",
                "<b>Scope:</b> Future strategy evaluations",
            ]
        pending = {"action": action, "payload": payload, "expires": (datetime.now(UTC) + timedelta(minutes=2)).isoformat(), "step": 0, "required": 2 if live and action in {"close", "close_all", "manual_order", "set_risk", "enable_strategy", "disable_strategy"} else 1, "key": f"{state.chat_id}:{action}:{int(datetime.now(UTC).timestamp())}"}
        state.context["pending_action"] = json.dumps(pending); self.states.save(state)
        summary = "\n".join(details) if details else "This changes runtime state."
        return AssistantResponse(f"<b>Confirm {html.escape(action.replace('_', ' ').title())}</b>\n\n{summary}\n\nNothing has been executed yet.", action, markup=confirmation_menu(action))

    async def stage_close_ticket(self, chat_id: str, ticket: str, *, authorized_admin: bool = False) -> AssistantResponse:
            """Stage a confirmed close for one exact position ticket from the inline position menu."""
            action = "close"
            if not authorized_admin:
                return AssistantResponse(
                    "<b>Authorization required</b>\n\nThis action is restricted to an authorized administrator.",
                    action,
                    markup=main_menu(),
                )
            if not ticket:
                return AssistantResponse(
                    "<b>No position selected</b>\n\nNo position ticket was provided.",
                    action,
                    markup=assistant_menu(("Open Positions", "positions")),
                )
            positions = await self.services.positions() or []
            ticket_value = str(ticket)
            matching = [
                item
                for item in positions
                if str(item.get("ticket") or item.get("position_id")) == ticket_value
            ]
            if len(matching) != 1:
                return AssistantResponse(
                    "<b>Position not found</b>\n\nThat position is no longer open or is not on the configured account.",
                    action,
                    markup=assistant_menu(("Open Positions", "positions")),
                )
            position = matching[0]
            state = self.states.get(chat_id)
            profile = self.services.profile_provider() if self.services.profile_provider else None
            live = bool(profile and profile.runtime_mode == "live")
            payload = {
                "ticket": ticket_value,
                "volume": str(position.get("volume") or ""),
                "entry": str(position.get("price_open") or ""),
                "sl": str(position.get("sl") or ""),
                "tp": str(position.get("tp") or ""),
            }
            details = [
                f"<b>Ticket:</b> #{html.escape(ticket_value)}",
                f"<b>Symbol:</b> {html.escape(str(position.get('symbol') or 'Unknown'))}",
                f"<b>Volume:</b> {html.escape(payload['volume'])}",
                f"<b>Entry:</b> {html.escape(payload['entry'] or 'Unavailable')}",
                f"<b>SL / TP:</b> {html.escape(payload['sl'] or '-')} / {html.escape(payload['tp'] or '-')}",
            ]
            pending = {
                "action": action,
                "payload": payload,
                "expires": (datetime.now(UTC) + timedelta(minutes=2)).isoformat(),
                "step": 0,
                "required": 2 if live else 1,
                "key": f"{state.chat_id}:{action}:{ticket_value}:{int(datetime.now(UTC).timestamp())}",
            }
            state.context["pending_action"] = json.dumps(pending)
            self.states.save(state)
            summary = "\n".join(details)
            return AssistantResponse(
                f"<b>Confirm Close Position #{html.escape(ticket_value)}</b>\n\n{summary}\n\nNothing has been executed yet.",
                action,
                markup=confirmation_menu(action),
            )

    async def _confirm(self, chat_id, state, authorized):
        raw = state.context.get("pending_action")
        if not authorized or not raw: return AssistantResponse("<b>No pending action</b>\n\nInformation is not currently available.", "confirm", markup=main_menu())
        pending = json.loads(raw)
        if datetime.fromisoformat(pending["expires"]) < datetime.now(UTC):
            state.context.pop("pending_action", None); self.states.save(state)
            return AssistantResponse("<b>Confirmation expired</b>\n\nRequest the action again.", "confirm", markup=main_menu())
        pending["step"] += 1
        if pending["step"] < pending["required"]:
            state.context["pending_action"] = json.dumps(pending); self.states.save(state)
            return AssistantResponse("<b>Live action: confirm again</b>\n\nA second confirmation is required. No order has been sent.", "confirm", markup=confirmation_menu(pending["action"], True))
        if state.context.get("completed_action") == pending["key"]:
            result = "This confirmed action was already processed."
        else:
            result = await self.services.execute(pending["action"], {**pending["payload"], "idempotency_key": pending["key"]})
            state.context["completed_action"] = pending["key"]
        state.context.pop("pending_action", None); self.states.save(state)
        if isinstance(result, dict):
            succeeded = bool(result.get("success"))
            title = str(result.get("title") or ("Action completed" if succeeded else "Action rejected"))
            message = str(result.get("message") or ("Completed." if succeeded else "No action was executed."))
        else:
            message = str(result if result is not None else "Completed.")
            succeeded = not message.lower().startswith(("order rejected", "action rejected", "failed", "error"))
            title = "Action completed" if succeeded else "Action rejected"
        if self.audit:
            self.audit.record(
                chat_id,
                "executed" if succeeded else "rejected",
                pending["action"],
                source="aurex",
                detail=result,
            )
        markup = main_menu()
        if isinstance(result, dict) and result.get("suggested_command"):
            safe_lot = html.escape(str(result.get("safe_lot") or "safe"))
            markup = assistant_menu(
                (f"Use Safe Lot {safe_lot}", f"assistant:{result['suggested_command']}"),
                ("Risk Settings", "risk"),
            )
        return AssistantResponse(
            f"<b>{html.escape(title)}</b>\n\n{html.escape(message)}",
            "confirm",
            markup=markup,
        )

    @staticmethod
    def _resolve(entities, state):
        return ExtractedEntities(
            entities.symbol or state.selected_symbol,
            entities.timeframe or state.selected_timeframe,
            entities.period,
            entities.session,
            entities.outcome,
            entities.trade_id or state.last_referenced_trade,
            entities.mode,
            entities.direction,
            entities.target_price,
            entities.lot_multiplier,
            entities.requested_lot,
            entities.risk_percent,
            entities.strategy_id,
        )

    @staticmethod
    def _same_symbol(actual, requested):
        if not requested: return True
        left, right = str(actual or "").upper(), requested.upper()
        return (left.startswith("XAU") and right.startswith("XAU")) or (left.startswith("BTC") and right.startswith("BTC")) or left == right

    @staticmethod
    def _items(title, items):
        if items is None:
            return UNAVAILABLE
        if not items:
            noun = "open positions" if title.lower() == "positions" else "pending orders"
            return (
                f"<b>AUREX | {html.escape(title)}</b>\n\n"
                f"Live MT5 reports no {noun} on the configured account."
            )
        lines = [f"<b>AUREX | {html.escape(title)}</b>", ""]
        for item in items[:10]:
            ticket = item.get("ticket") or item.get("position_id") or item.get("order") or "-"
            symbol = item.get("symbol") or "Unknown"; volume = item.get("volume") or item.get("volume_current") or "-"
            profit = item.get("profit")
            pnl = AurexConversationAssistant._display_number(profit) if profit is not None else None
            lines.append(f"<b>{html.escape(str(symbol))} #{html.escape(str(ticket))}</b>\nVolume {html.escape(str(volume))}" + (f" | P/L {html.escape(pnl)}" if pnl is not None else ""))
        return "\n\n".join(lines)

    @staticmethod
    def _display_number(value):
        try:
            return format(Decimal(str(value)).quantize(Decimal("0.01")), "f")
        except (InvalidOperation, ValueError):
            return str(value)

    @staticmethod
    def _records(title, records):
        if not records: return UNAVAILABLE
        lines = [f"<b>{html.escape(title)}</b>", ""]
        for record in records[:8]: lines.append(f"<b>{html.escape(record.symbol)} | {html.escape(record.outcome.upper())}</b>\n{html.escape(record.strategy)} | Confidence {record.confidence:.0f}% | P/L {html.escape(str(record.profit))}")
        return "\n\n".join(lines)

    @staticmethod
    def _report(report, title):
        if report is None: return UNAVAILABLE
        return AurexResponseComposer.mapping(title, {"Period": report.period.title(), "Trades": report.trades, "Wins": report.wins, "Losses": report.losses, "Net P/L": report.net_profit, "Win Rate": f"{report.win_rate:.1%}", "Maximum Drawdown": report.maximum_drawdown})

    @staticmethod
    def _summary(records):
        if not records: return "No completed evidence"
        completed = [x for x in records if x.outcome != "open"]
        return f"{len(completed)} trades | P/L {sum((x.profit for x in completed), start=0)}"

    @staticmethod
    def _crypto(result):
        values = (
            ("Market", f"{result.symbol} ({result.broker_symbol}) {result.timeframe.value}"),
            ("Quote time", result.observed_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
            ("Bid / Ask", f"{result.bid} / {result.ask}"),
            ("Mid price", result.mid),
            ("Spread", result.spread),
            ("Trend", result.trend.title()),
            ("Confluence", f"{result.confluence.title()} ({result.confluence_score:.0%})"),
            ("Support / Resistance", f"{result.support or '-'} / {result.resistance or '-'}"),
            ("ATR / RSI", f"{result.atr or '-'} / {f'{result.rsi:.1f}' if result.rsi is not None else '-'}"),
            ("EMA 20 / 50", f"{result.ema_fast or '-'} / {result.ema_slow or '-'}"),
        )
        lines = ["<b>AUREX | Crypto Analyzer</b>", ""]
        lines.extend(
            f"<b>{html.escape(label)}:</b> {html.escape(str(value))}" for label, value in values
        )
        lines.extend(("", "<b>Multi-timeframe structure</b>"))
        lines.extend(f"- {html.escape(item)}" for item in result.timeframe_trends or ("Unavailable",))
        lines.extend(("", "<b>Detected structure</b>"))
        lines.append(html.escape(", ".join(result.signals) or "No confirmed trigger"))
        lines.extend(("", "<b>Strategy engine votes</b>"))
        lines.extend(f"- {html.escape(item)}" for item in result.strategy_votes or ("No strategy proposal",))
        lines.extend(("", "<i>Price is the current MT5 broker quote, not a Gemini estimate.</i>"))
        return "\n".join(lines)


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", text.lower()).strip()


def word_match(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None
