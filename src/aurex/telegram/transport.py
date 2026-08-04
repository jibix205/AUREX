"""Telegram Bot API transport isolated from AUREX control/business services."""

import asyncio
import json
import ssl
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from aurex.secrets import SecretProvider


class TelegramTransportError(RuntimeError): pass

class TelegramHttpClient(Protocol):
    async def post(self, url: str, payload: Mapping[str, object]) -> Mapping[str, object]: ...

class UrllibTelegramHttpClient:
    """Dependency-free Bot API HTTP client; network use occurs only in this transport."""
    async def post(self, url: str, payload: Mapping[str, object]) -> Mapping[str, object]:
        def request() -> Mapping[str, object]:
            data = json.dumps(payload).encode("utf-8")
            context = _telegram_ssl_context()
            timeout = _http_timeout(payload)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=timeout, context=context) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                body = error.read().decode("utf-8", errors="replace")
                try:
                    response = json.loads(body)
                except json.JSONDecodeError:
                    raise TelegramTransportError(f"Telegram API HTTP {error.code}.") from error
                description = response.get("description") or f"Telegram API HTTP {error.code}."
                raise TelegramTransportError(str(description)) from error
        return await asyncio.to_thread(request)

    async def post_file(
        self,
        url: str,
        payload: Mapping[str, object],
        field_name: str,
        path: Path,
    ) -> Mapping[str, object]:
        def request() -> Mapping[str, object]:
            boundary = f"----AUREX{uuid.uuid4().hex}"
            body = bytearray()
            for key, value in payload.items():
                body.extend(f"--{boundary}\r\n".encode())
                body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode())
                body.extend(str(value).encode("utf-8"))
                body.extend(b"\r\n")
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(
                f'Content-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'
                "Content-Type: image/png\r\n\r\n".encode()
            )
            body.extend(path.read_bytes())
            body.extend(f"\r\n--{boundary}--\r\n".encode())
            headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
            context = _telegram_ssl_context()
            with urllib.request.urlopen(
                urllib.request.Request(url, data=bytes(body), headers=headers),
                timeout=30,
                context=context,
            ) as response:
                return json.loads(response.read().decode("utf-8"))

        return await asyncio.to_thread(request)

    async def download(self, url: str, destination: Path, max_bytes: int) -> None:
        def request() -> None:
            context = _telegram_ssl_context()
            destination.parent.mkdir(parents=True, exist_ok=True)
            received = 0
            try:
                with (
                    urllib.request.urlopen(url, timeout=30, context=context) as response,
                    destination.open("wb") as output,
                ):
                    while chunk := response.read(64 * 1024):
                        received += len(chunk)
                        if received > max_bytes:
                            raise TelegramTransportError("Telegram image exceeds the 10 MB limit.")
                        output.write(chunk)
            except Exception:
                destination.unlink(missing_ok=True)
                raise

        await asyncio.to_thread(request)


def _telegram_ssl_context() -> ssl.SSLContext:
    """Use bundled CA roots when available so Windows Python can verify Telegram TLS."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())

class TelegramBotTransport:
    def __init__(self, secrets: SecretProvider, token_key: str, client: TelegramHttpClient | None = None, retries: int = 3) -> None:
        self._secrets, self._token_key, self._client, self._retries = secrets, token_key, client or UrllibTelegramHttpClient(), retries

    async def send_message(self, chat_id: str, text: str, reply_markup: Mapping[str, object] | None = None, parse_mode: str | None = None) -> Mapping[str, object]:
        payload: dict[str, object] = {"chat_id": chat_id, "text": text}
        if reply_markup: payload["reply_markup"] = reply_markup
        if parse_mode: payload["parse_mode"] = parse_mode
        return await self._call("sendMessage", payload)

    async def edit_message(self, chat_id: str, message_id: str | int, text: str, reply_markup: Mapping[str, object] | None = None, parse_mode: str | None = None) -> Mapping[str, object]:
        payload: dict[str, object] = {"chat_id": chat_id, "message_id": message_id, "text": text}
        if reply_markup: payload["reply_markup"] = reply_markup
        if parse_mode: payload["parse_mode"] = parse_mode
        return await self._call("editMessageText", payload)

    async def answer_callback(self, callback_id: str) -> Mapping[str, object]:
        return await self._call("answerCallbackQuery", {"callback_query_id": callback_id})

    async def delete_message(self, chat_id: str, message_id: str | int) -> Mapping[str, object]:
        return await self._call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    async def send_photo(
        self,
        chat_id: str,
        path: Path,
        caption: str = "",
        parse_mode: str | None = None,
    ) -> Mapping[str, object]:
        payload: dict[str, object] = {"chat_id": chat_id}
        if caption:
            payload["caption"] = caption
        if parse_mode:
            payload["parse_mode"] = parse_mode
        return await self._call_file("sendPhoto", payload, "photo", path)

    async def updates(self, offset: int | None = None) -> list[Mapping[str, object]]:
        payload: dict[str, object] = {"timeout": 20}
        if offset is not None: payload["offset"] = offset
        result = await self._call("getUpdates", payload)
        return list(result.get("result", []))

    async def download_file(self, file_id: str, destination: Path, max_bytes: int = 10 * 1024 * 1024) -> Path:
        metadata = await self._call("getFile", {"file_id": file_id})
        result = metadata.get("result")
        file_path = result.get("file_path") if isinstance(result, Mapping) else None
        if not isinstance(file_path, str) or not file_path or ".." in file_path:
            raise TelegramTransportError("Telegram did not return a valid media path.")
        token = self._secrets.get_secret(self._token_key) if hasattr(self._secrets, "get_secret") else self._secrets.retrieve(self._token_key)
        downloader = getattr(self._client, "download", None)
        if not token or downloader is None:
            raise TelegramTransportError("Telegram media download is unavailable.")
        await downloader(f"https://api.telegram.org/file/bot{token}/{file_path}", destination, max_bytes)
        return destination

    async def _call(self, method: str, payload: Mapping[str, object]) -> Mapping[str, object]:
        token = self._secrets.get_secret(self._token_key) if hasattr(self._secrets, 'get_secret') else self._secrets.retrieve(self._token_key)
        if not token: raise TelegramTransportError("Telegram bot token is unavailable.")
        url = f"https://api.telegram.org/bot{token}/{method}"
        error: Exception | None = None
        attempts = 1 if method == "getUpdates" else self._retries
        for attempt in range(attempts):
            try:
                result = await self._client.post(url, payload)
                if result.get("ok") is True: return result
                description = result.get("description") or "Telegram API returned an unsuccessful response."
                raise TelegramTransportError(str(description))
            except Exception as exc:
                error = exc
                if attempt + 1 < attempts: await asyncio.sleep(2 ** attempt)
        message = f"Telegram transport request failed: {error}" if error else "Telegram transport request failed."
        raise TelegramTransportError(message) from error

    async def _call_file(self, method: str, payload: Mapping[str, object], field_name: str, path: Path):
        token = self._secrets.get_secret(self._token_key) if hasattr(self._secrets, "get_secret") else self._secrets.retrieve(self._token_key)
        if not token:
            raise TelegramTransportError("Telegram bot token is unavailable.")
        if not path.is_file():
            raise TelegramTransportError(f"Telegram media file is unavailable: {path}")
        sender = getattr(self._client, "post_file", None)
        if sender is None:
            raise TelegramTransportError("Telegram HTTP client does not support media uploads.")
        result = await sender(f"https://api.telegram.org/bot{token}/{method}", payload, field_name, path)
        if result.get("ok") is not True:
            raise TelegramTransportError(str(result.get("description") or "Telegram media upload failed."))
        return result


def _http_timeout(payload: Mapping[str, object]) -> float:
    """Keep the client alive longer than Telegram's server-side long poll."""
    try:
        long_poll = float(payload.get("timeout", 0))
    except (TypeError, ValueError):
        long_poll = 0
    return max(20.0, long_poll + 10.0)
