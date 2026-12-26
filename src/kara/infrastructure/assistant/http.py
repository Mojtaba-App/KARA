"""Bounded HTTPS transport and provider-specific assistant requests."""

from __future__ import annotations

import json
import ssl
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from kara.domain.assistant import (
    PROVIDER_ANTHROPIC,
    PROVIDER_GOOGLE,
    AssistantEndpoint,
    AssistantValidationError,
)

_MAX_RESPONSE_BYTES = 1_000_000
_TIMEOUT_SECONDS = 25


class HttpTransport(Protocol):
    """Port for one bounded HTTP request."""

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, bytes]:
        """Return status code and response body."""


class UrllibTransport:
    """Standard-library HTTPS transport with size and timeout limits."""

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, bytes]:
        request = Request(url, data=body, headers=headers, method=method)
        context = ssl.create_default_context()
        try:
            with urlopen(request, timeout=timeout, context=context) as response:
                payload = response.read(_MAX_RESPONSE_BYTES + 1)
                status = int(getattr(response, "status", 200))
        except HTTPError as exc:
            payload = exc.read(_MAX_RESPONSE_BYTES + 1)
            status = int(exc.code)
        except URLError as exc:
            raise AssistantValidationError("اتصال به ارائه‌کننده برقرار نشد.") from exc
        except TimeoutError as exc:
            raise AssistantValidationError("مهلت اتصال به ارائه‌کننده تمام شد.") from exc
        if len(payload) > _MAX_RESPONSE_BYTES:
            raise AssistantValidationError("پاسخ ارائه‌کننده بیش از حد بزرگ است.")
        return status, payload


def probe_connection(
    transport: HttpTransport,
    endpoint: AssistantEndpoint,
    api_key: str,
) -> str:
    """Probe the provider with a tiny request and return a Persian success message."""
    complete(transport, endpoint, api_key, "Reply with the single word OK.", "ping")
    return "اتصال برقرار شد."


def complete(
    transport: HttpTransport,
    endpoint: AssistantEndpoint,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
) -> str:
    """Send one chat-style request and return the model text."""
    if endpoint.provider == PROVIDER_ANTHROPIC:
        return _complete_anthropic(transport, endpoint, api_key, system_prompt, user_prompt)
    if endpoint.provider == PROVIDER_GOOGLE:
        return _complete_google(transport, endpoint, api_key, system_prompt, user_prompt)
    return _complete_openai(transport, endpoint, api_key, system_prompt, user_prompt)


def _complete_openai(
    transport: HttpTransport,
    endpoint: AssistantEndpoint,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
) -> str:
    status, payload = transport.request(
        "POST",
        f"{endpoint.base_url}/chat/completions",
        {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json.dumps(
            {
                "model": endpoint.model,
                "temperature": 0.3,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        _TIMEOUT_SECONDS,
    )
    data = _parse_json(status, payload)
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AssistantValidationError("پاسخ ارائه‌کننده قابل خواندن نیست.")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    return _require_text(content)


def _complete_anthropic(
    transport: HttpTransport,
    endpoint: AssistantEndpoint,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
) -> str:
    status, payload = transport.request(
        "POST",
        f"{endpoint.base_url}/messages",
        {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json.dumps(
            {
                "model": endpoint.model,
                "max_tokens": 800,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        _TIMEOUT_SECONDS,
    )
    data = _parse_json(status, payload)
    blocks = data.get("content")
    if not isinstance(blocks, list) or not blocks:
        raise AssistantValidationError("پاسخ ارائه‌کننده قابل خواندن نیست.")
    first = blocks[0] if isinstance(blocks[0], dict) else {}
    return _require_text(first.get("text"))


def _complete_google(
    transport: HttpTransport,
    endpoint: AssistantEndpoint,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
) -> str:
    status, payload = transport.request(
        "POST",
        f"{endpoint.base_url}/models/{endpoint.model}:generateContent",
        {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        _TIMEOUT_SECONDS,
    )
    data = _parse_json(status, payload)
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise AssistantValidationError("پاسخ ارائه‌کننده قابل خواندن نیست.")
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list) or not parts or not isinstance(parts[0], dict):
        raise AssistantValidationError("پاسخ ارائه‌کننده قابل خواندن نیست.")
    return _require_text(parts[0].get("text"))


def _parse_json(status: int, payload: bytes) -> dict[str, object]:
    if status in {401, 403}:
        raise AssistantValidationError("کلید یا دسترسی ارائه‌کننده پذیرفته نشد.")
    if status == 404:
        raise AssistantValidationError("مدل یا نشانی ارائه‌کننده پیدا نشد.")
    if status == 429:
        raise AssistantValidationError("محدودیت درخواست ارائه‌کننده پر شده است.")
    if status >= 400:
        raise AssistantValidationError("ارائه‌کننده درخواست را نپذیرفت.")
    try:
        loaded = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AssistantValidationError("پاسخ ارائه‌کننده JSON معتبر نیست.") from exc
    if not isinstance(loaded, dict):
        raise AssistantValidationError("پاسخ ارائه‌کننده قابل خواندن نیست.")
    return loaded


def _require_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AssistantValidationError("ارائه‌کننده متن خالی برگرداند.")
    return value.strip()
