"""Profile-scoped API-key storage that never writes plaintext secrets."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Protocol

from kara.domain.assistant import ASSISTANT_PROVIDERS, AssistantValidationError, validate_api_key


class SecretStore(Protocol):
    """Port for saving and loading provider keys."""

    def save(self, profile_id: str, provider: str, api_key: str) -> None:
        """Persist one provider key for a profile."""

    def load(self, profile_id: str, provider: str) -> str | None:
        """Return the stored key, or None when missing."""

    def delete(self, profile_id: str, provider: str) -> None:
        """Remove one stored provider key."""

    def has_key(self, profile_id: str, provider: str) -> bool:
        """Return whether a key is stored for the profile and provider."""


class MemorySecretStore:
    """In-memory secret store for tests and sessions without a writable store."""

    def __init__(self) -> None:
        self._keys: dict[tuple[str, str], str] = {}

    def save(self, profile_id: str, provider: str, api_key: str) -> None:
        self._keys[(profile_id, provider)] = validate_api_key(api_key)

    def load(self, profile_id: str, provider: str) -> str | None:
        return self._keys.get((profile_id, provider))

    def delete(self, profile_id: str, provider: str) -> None:
        self._keys.pop((profile_id, provider), None)

    def has_key(self, profile_id: str, provider: str) -> bool:
        return (profile_id, provider) in self._keys


class DpapiSecretStore:
    """Windows DPAPI store that keeps ciphertext under the app config directory."""

    def __init__(self, directory: Path) -> None:
        self._directory = Path(directory)

    def save(self, profile_id: str, provider: str, api_key: str) -> None:
        payload = self._read_all(profile_id)
        payload[provider] = validate_api_key(api_key)
        self._write_all(profile_id, payload)

    def load(self, profile_id: str, provider: str) -> str | None:
        return self._read_all(profile_id).get(provider)

    def delete(self, profile_id: str, provider: str) -> None:
        payload = self._read_all(profile_id)
        if provider in payload:
            del payload[provider]
            self._write_all(profile_id, payload)

    def has_key(self, profile_id: str, provider: str) -> bool:
        return provider in self._read_all(profile_id)

    def _path(self, profile_id: str) -> Path:
        safe_id = "".join(char for char in profile_id if char.isalnum() or char in {"-", "_"})
        if not safe_id:
            raise AssistantValidationError("شناسه پروفایل برای ذخیره کلید نامعتبر است.")
        return self._directory / f"{safe_id}.bin"

    def _read_all(self, profile_id: str) -> dict[str, str]:
        path = self._path(profile_id)
        if not path.is_file():
            return {}
        raw = _unprotect(path.read_bytes())
        try:
            loaded = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AssistantValidationError("فایل کلید دستیار قابل خواندن نیست.") from exc
        if not isinstance(loaded, dict):
            raise AssistantValidationError("فایل کلید دستیار نامعتبر است.")
        cleaned: dict[str, str] = {}
        for key, value in loaded.items():
            if key in ASSISTANT_PROVIDERS and isinstance(value, str) and value:
                cleaned[key] = value
        return cleaned

    def _write_all(self, profile_id: str, payload: dict[str, str]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._path(profile_id)
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        path.write_bytes(_protect(encoded))


def _protect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise AssistantValidationError("ذخیره امن کلید فقط در ویندوز در دسترس است.")
    return _crypt_protect(data, protect=True)


def _unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise AssistantValidationError("خواندن امن کلید فقط در ویندوز در دسترس است.")
    return _crypt_protect(data, protect=False)


def _crypt_protect(data: bytes, *, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    inbound = DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    outbound = DataBlob()
    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(inbound),
            "KARA assistant",
            None,
            None,
            None,
            0,
            ctypes.byref(outbound),
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(inbound),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(outbound),
        )
    if not ok:
        raise AssistantValidationError("ذخیره امن کلید در ویندوز ناموفق بود.")
    try:
        return ctypes.string_at(outbound.pbData, outbound.cbData)
    finally:
        kernel32.LocalFree(outbound.pbData)
