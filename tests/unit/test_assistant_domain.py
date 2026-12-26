"""Assistant provider, URL, and prompt validation tests."""

import pytest

from kara.domain.assistant import (
    DEFAULT_ASSISTANT_GUIDE,
    AssistantValidationError,
    bound_prompt,
    compose_system_prompt,
    resolve_endpoint,
    validate_api_key,
    validate_base_url,
    validate_guide,
)
from kara.infrastructure.assistant.secrets import MemorySecretStore


def test_gapgpt_and_compatible_urls_must_be_https() -> None:
    endpoint = resolve_endpoint(
        "gapgpt",
        "gpt-4o",
        gapgpt_base_url="https://api.gapgpt.ir/v1",
        compatible_base_url="https://example.invalid/v1",
    )
    assert endpoint.base_url == "https://api.gapgpt.ir/v1"
    with pytest.raises(AssistantValidationError):
        validate_base_url("http://api.gapgpt.ir/v1")
    local = validate_base_url("http://127.0.0.1:8080/v1", allow_local_http=True)
    assert local.endswith("/v1")


def test_api_keys_and_prompts_are_bounded() -> None:
    assert validate_api_key("  sk-test  ") == "sk-test"
    with pytest.raises(AssistantValidationError):
        validate_api_key("")
    with pytest.raises(AssistantValidationError):
        bound_prompt("   ")
    store = MemorySecretStore()
    store.save("profile-a", "openai", "secret-a")
    store.save("profile-b", "openai", "secret-b")
    assert store.load("profile-a", "openai") == "secret-a"
    assert store.load("profile-b", "openai") == "secret-b"
    store.delete("profile-a", "openai")
    assert store.has_key("profile-a", "openai") is False


def test_assistant_guide_and_system_prompt_stay_bounded() -> None:
    assert validate_guide("  ") == DEFAULT_ASSISTANT_GUIDE
    assert "مخاطبین" in DEFAULT_ASSISTANT_GUIDE
    prompt = compose_system_prompt("کوتاه بنویس.", "بخش فعال: یادداشت‌ها")
    assert "کوتاه بنویس." in prompt
    assert "یادداشت‌ها" in prompt
    with pytest.raises(AssistantValidationError):
        validate_guide("x" * 6_001)
