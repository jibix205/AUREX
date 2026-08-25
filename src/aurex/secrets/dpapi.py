"""Windows DPAPI secret provider.

Encrypted blobs are stored as binary files. The encryption key is managed by
Windows DPAPI under the current Windows user context, never by AUREX.
"""
import ctypes
import hashlib
import os
from ctypes import wintypes
from pathlib import Path


class DPAPIUnavailableError(RuntimeError): pass

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

class WindowsDPAPISecretProvider:
    def __init__(self, directory: Path) -> None:
        if os.name != "nt":
            raise DPAPIUnavailableError("Windows DPAPI is available only on Windows.")
        self._directory = directory
        self._crypt32 = ctypes.windll.crypt32
        self._kernel32 = ctypes.windll.kernel32

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self._directory / f"{digest}.dpapi"

    @staticmethod
    def _blob(data: bytes) -> tuple[_DATA_BLOB, object]:
        buffer = ctypes.create_string_buffer(data)
        return _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer

    def store(self, key: str, value: str) -> None:
        source, _keepalive = self._blob(value.encode("utf-8"))
        target = _DATA_BLOB()
        if not self._crypt32.CryptProtectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
            raise ctypes.WinError()
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            self._path(key).write_bytes(ctypes.string_at(target.pbData, target.cbData))
        finally:
            self._kernel32.LocalFree(target.pbData)

    def retrieve(self, key: str) -> str | None:
        path = self._path(key)
        if not path.exists(): return None
        source, _keepalive = self._blob(path.read_bytes())
        target = _DATA_BLOB()
        if not self._crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(target.pbData, target.cbData).decode("utf-8")
        finally:
            self._kernel32.LocalFree(target.pbData)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
