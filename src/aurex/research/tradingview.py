"""Research-only connector backed by the user's TradingView-API repository.

The repository is a Node package. AUREX keeps its protocol code out of Python
and talks to a small, line-oriented Node adapter that imports the repository
package. The adapter has no MT5, order, or strategy dependencies; its only
output is symbol metadata and canonical OHLCV rows for research.

TradingView sessions may be anonymous (public-feed entitlement) or use an
existing ``sessionid``/``sessionid_sign`` pair. AUREX never performs password
login, persists cookies, prints tokens, or sends credentials to Telegram.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict, Field

from aurex.market.models import Candle, Timeframe

if TYPE_CHECKING:
    from aurex.runtime.env import EnvSecretProvider


class ProviderError(RuntimeError):
    """Sanitized provider/transport error; secrets are never included."""


class AdapterRunner(Protocol):
    async def run(self, request: Mapping[str, object]) -> Mapping[str, object]: ...


class ProviderCapabilities(BaseModel):
    """Capabilities and practical limits of the TradingView-API package."""

    model_config = ConfigDict(frozen=True)

    provider: str
    historical_ohlcv: bool = True
    symbol_lookup: bool = True
    latest_candle: bool = True
    incremental_updates: bool = True
    websocket: bool = True
    webhook_reception: bool = False
    pagination: bool = True
    max_page_size: int = Field(default=5000, gt=0)
    supported_timeframes: tuple[str, ...] = ()
    rate_limit_note: str = (
        "TradingView feed, entitlement, and server limits apply; AUREX requests "
        "bounded chunks and reports partial/failed ranges instead of fabricating bars."
    )


class ConnectionStatus(BaseModel):
    """Safe status projection; no credential value is ever returned."""

    model_config = ConfigDict(frozen=True)

    provider: str
    connected: bool
    authenticated: bool
    last_successful_request: datetime | None = None
    detail: str = ""
    capabilities: ProviderCapabilities | None = None


class SubprocessTradingViewAdapter:
    """Run the repository-backed Node adapter without leaking its environment."""

    def __init__(self, script: Path | None = None, *, timeout_seconds: float = 45.0) -> None:
        root = Path(__file__).resolve().parents[3]
        self.script = script or root / "tools" / "tradingview_adapter" / "adapter.js"
        self.timeout_seconds = max(5.0, timeout_seconds)

    async def run(self, request: Mapping[str, object]) -> Mapping[str, object]:
        if not self.script.exists():
            raise ProviderError("TradingView adapter script is not installed.")

        def invoke() -> Mapping[str, object]:
            try:
                completed = subprocess.run(
                    ["node", str(self.script)],
                    input=json.dumps(dict(request), separators=(",", ":")),
                    text=True,
                    capture_output=True,
                    timeout=self.timeout_seconds,
                    check=False,
                    env=os.environ.copy(),
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise ProviderError("TradingView adapter process failed.") from error
            raw = (completed.stdout or "").strip().splitlines()
            if not raw:
                raise ProviderError("TradingView adapter returned no response.")
            try:
                payload = json.loads(raw[-1])
            except json.JSONDecodeError as error:
                raise ProviderError("TradingView adapter returned invalid data.") from error
            if not isinstance(payload, Mapping):
                raise ProviderError("TradingView adapter returned invalid data.")
            if completed.returncode != 0 or payload.get("ok") is False:
                raise ProviderError(_sanitize_error(str(payload.get("error") or "TradingView request failed.")))
            return payload

        return await asyncio.to_thread(invoke)


class TradingViewApiConnector:
    """Canonical AUREX research connector for ``jibix205/TradingView-API``."""

    provider = "TradingView-API (jibix205/TradingView-API)"
    source = "TRADINGVIEW_API"
    _timeframes = {
        Timeframe.M1: "1",
        Timeframe.M5: "5",
        Timeframe.M15: "15",
        Timeframe.M30: "30",
        Timeframe.H1: "60",
        Timeframe.H4: "240",
        Timeframe.D1: "D",
    }

    def __init__(
        self,
        secrets: EnvSecretProvider,
        *,
        runner: AdapterRunner | None = None,
        adapter: Path | None = None,
        session_token_name: str = "AUREX_TRADINGVIEW_SESSION_TOKEN",
        session_signature_name: str = "AUREX_TRADINGVIEW_SESSION_SIGNATURE",
        symbol_map_name: str = "AUREX_TRADINGVIEW_SYMBOL_MAP",
        page_size: int = 5000,
        max_retries: int = 2,
    ) -> None:
        self._secrets = secrets
        self._runner = runner or SubprocessTradingViewAdapter(adapter)
        self._session_token_name = session_token_name
        self._session_signature_name = session_signature_name
        self._symbol_map_name = symbol_map_name
        self._page_size = max(1, min(page_size, 5000))
        self._max_retries = max(1, max_retries)
        self._last_success: datetime | None = None

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider=self.provider,
            supported_timeframes=tuple(item.value for item in self._timeframes),
            max_page_size=self._page_size,
        )

    @property
    def authenticated(self) -> bool:
        return self._secrets.has_secret(self._session_token_name)

    def status(self) -> ConnectionStatus:
        return ConnectionStatus(
            provider=self.provider,
            connected=False,
            authenticated=self.authenticated,
            last_successful_request=self._last_success,
            detail=(
                "Existing TradingView session configured; connection test required."
                if self.authenticated
                else "Anonymous public-feed mode; connection test required."
            ),
            capabilities=self.capabilities,
        )

    async def test_connection(self) -> ConnectionStatus:
        try:
            await self._request({"operation": "test", "symbol": self._default_symbol()})
        except ProviderError as error:
            return ConnectionStatus(
                provider=self.provider,
                connected=False,
                authenticated=self.authenticated,
                last_successful_request=self._last_success,
                detail=str(error),
                capabilities=self.capabilities,
            )
        return ConnectionStatus(
            provider=self.provider,
            connected=True,
            authenticated=self.authenticated,
            last_successful_request=self._last_success,
            detail=(
                "TradingView websocket/search connection valid (authenticated session)."
                if self.authenticated
                else "TradingView public-feed connection valid (anonymous entitlement)."
            ),
            capabilities=self.capabilities,
        )

    async def search_symbols(self, query: str) -> tuple[Mapping[str, object], ...]:
        payload = await self._request({"operation": "search", "query": query})
        values = payload.get("symbols", ())
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            return ()
        return tuple(item for item in values if isinstance(item, Mapping))

    async def fetch_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        start: datetime,
        end: datetime | None = None,
    ) -> tuple[Candle, ...]:
        canonical = symbol.upper().replace("/", "")
        interval = self._timeframes.get(timeframe)
        if interval is None:
            raise ProviderError(f"Unsupported timeframe: {timeframe}.")
        start_utc = _utc(start)
        end_utc = _utc(end) if end is not None else datetime.now(UTC)
        if end_utc < start_utc:
            raise ProviderError("End timestamp precedes start timestamp.")
        payload = await self._request(
            {
                "operation": "history",
                "symbol": self._provider_symbol(canonical),
                "timeframe": interval,
                "start": int(start_utc.timestamp()),
                "end": int(end_utc.timestamp()),
                "page_size": self._page_size,
                "timeframe_seconds": timeframe.seconds,
            }
        )
        values = payload.get("candles", ())
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            raise ProviderError("TradingView returned no candle list.")
        candles: list[Candle] = []
        for item in values:
            if isinstance(item, Mapping):
                candles.append(_parse_candle(canonical, timeframe, item))
        return tuple(sorted((item for item in candles if start_utc <= item.open_time <= end_utc), key=lambda item: item.open_time))

    async def _request(self, request: Mapping[str, object]) -> Mapping[str, object]:
        # SubprocessTradingViewAdapter inherits the process environment. Set
        # only the two credential variables for its short-lived child process.
        if isinstance(self._runner, SubprocessTradingViewAdapter):
            old = os.environ.copy()
            try:
                for name in (self._session_token_name, self._session_signature_name):
                    value = self._secrets.retrieve(name)
                    if value:
                        os.environ[name] = value
                return await self._run_with_retries(request)
            finally:
                for name in (self._session_token_name, self._session_signature_name):
                    if name in old:
                        os.environ[name] = old[name]
                    else:
                        os.environ.pop(name, None)
        return await self._run_with_retries(request)

    async def _run_with_retries(self, request: Mapping[str, object]) -> Mapping[str, object]:
        error: ProviderError | None = None
        for attempt in range(self._max_retries):
            try:
                payload = await self._runner.run(request)
                self._last_success = datetime.now(UTC)
                return payload
            except ProviderError as exc:
                error = exc
                if attempt + 1 < self._max_retries and _retryable(str(exc)):
                    await asyncio.sleep(2**attempt)
                    continue
                raise
        raise error or ProviderError("TradingView request failed.")

    def _provider_symbol(self, canonical: str) -> str:
        configured = self._secrets.retrieve(self._symbol_map_name) or ""
        return _parse_symbol_map(configured).get(canonical, canonical)

    def _default_symbol(self) -> str:
        return self._provider_symbol("EURUSD")


def _parse_candle(symbol: str, timeframe: Timeframe, value: Mapping[str, object]) -> Candle:
    raw_time = value.get("time") or value.get("timestamp") or value.get("open_time")
    if raw_time is None:
        raise ProviderError("TradingView candle has no timestamp.")
    try:
        timestamp = datetime.fromtimestamp(float(raw_time), tz=UTC)
        return Candle(
            symbol=symbol,
            timeframe=timeframe,
            open_time=timestamp,
            open=Decimal(str(value["open"])),
            high=Decimal(str(value["high"])),
            low=Decimal(str(value["low"])),
            close=Decimal(str(value["close"])),
            volume=Decimal(str(value.get("volume", "0"))),
        )
    except (KeyError, InvalidOperation, ValueError, TypeError, OverflowError) as error:
        raise ProviderError("TradingView returned an invalid OHLCV candle.") from error


def _parse_symbol_map(value: str) -> dict[str, str]:
    mappings: dict[str, str] = {}
    for item in value.split(","):
        if "=" not in item:
            continue
        canonical, qualified = item.split("=", 1)
        if canonical.strip() and qualified.strip():
            mappings[canonical.strip().upper().replace("/", "")] = qualified.strip().upper()
    return mappings


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _retryable(message: str) -> bool:
    lowered = message.lower()
    return any(item in lowered for item in ("timeout", "tempor", "unavailable", "reset", "socket"))


def _sanitize_error(message: str) -> str:
    sanitized = message.replace("sessionid_sign", "session signature").replace("sessionid", "session token")
    return sanitized[:240]


TradingViewConnector = TradingViewApiConnector
