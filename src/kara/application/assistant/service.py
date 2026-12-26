"""Assistant configuration, connection tests, and bounded completions."""

from __future__ import annotations

from kara.application.preferences.service import PreferenceService
from kara.domain.assistant import (
    AssistantEndpoint,
    AssistantValidationError,
    bound_prompt,
    compose_system_prompt,
    resolve_endpoint,
    task_instruction,
    validate_api_key,
)
from kara.domain.preferences import PreferenceSet
from kara.infrastructure.assistant.http import HttpTransport, complete, probe_connection
from kara.infrastructure.assistant.secrets import SecretStore


class AssistantService:
    """Coordinate profile-owned assistant settings, secrets, and provider calls."""

    def __init__(
        self,
        preferences: PreferenceService,
        secrets: SecretStore,
        transport: HttpTransport,
        *,
        allow_local_http: bool = False,
    ) -> None:
        self._preferences = preferences
        self._secrets = secrets
        self._transport = transport
        self._allow_local_http = allow_local_http

    def snapshot(self, profile_id: str) -> PreferenceSet:
        """Return the current profile preferences used by the assistant."""
        return self._preferences.load(profile_id)

    def has_key(self, profile_id: str, provider: str | None = None) -> bool:
        """Return whether the active or requested provider has a stored key."""
        prefs = self._preferences.load(profile_id)
        return self._secrets.has_key(profile_id, provider or prefs.assistant_provider)

    def save_key(self, profile_id: str, provider: str, api_key: str) -> None:
        """Store one provider key outside ordinary preferences."""
        self._secrets.save(profile_id, provider, validate_api_key(api_key))

    def clear_key(self, profile_id: str, provider: str) -> None:
        """Remove one stored provider key."""
        self._secrets.delete(profile_id, provider)

    def clear_all_keys(self, profile_id: str) -> None:
        """Remove every stored provider key for one profile."""
        prefs = self._preferences.load(profile_id)
        for provider in {
            prefs.assistant_provider,
            "openai",
            "anthropic",
            "google",
            "gapgpt",
            "compatible",
        }:
            self._secrets.delete(profile_id, provider)

    def is_ready(self, profile_id: str) -> bool:
        """Return whether the assistant can send a request for this profile."""
        prefs = self._preferences.load(profile_id)
        return prefs.assistant_enabled and self._secrets.has_key(
            profile_id, prefs.assistant_provider
        )

    def test_connection(self, profile_id: str) -> str:
        """Verify the active provider without sending user content."""
        endpoint, api_key = self._require_connection(profile_id)
        return probe_connection(self._transport, endpoint, api_key)

    def run_task(
        self,
        profile_id: str,
        task: str,
        text: str,
        *,
        section: str = "",
        app_context: str = "",
    ) -> str:
        """Run one assistant task against the active provider."""
        if not self.is_ready(profile_id):
            raise AssistantValidationError("دستیار هنوز فعال و متصل نشده است.")
        endpoint, api_key = self._require_connection(profile_id)
        prefs = self._preferences.load(profile_id)
        prompt = bound_prompt(text)
        instruction = task_instruction(task, section)
        return complete(
            self._transport,
            endpoint,
            api_key,
            compose_system_prompt(prefs.assistant_guide, app_context),
            f"{instruction}\n\n{prompt}",
        )

    def _require_connection(self, profile_id: str) -> tuple[AssistantEndpoint, str]:
        prefs = self._preferences.load(profile_id)
        api_key = self._secrets.load(profile_id, prefs.assistant_provider)
        if not api_key:
            raise AssistantValidationError("کلید ارائه‌کننده ذخیره نشده است.")
        endpoint = resolve_endpoint(
            prefs.assistant_provider,
            prefs.assistant_model,
            gapgpt_base_url=prefs.assistant_gapgpt_base_url,
            compatible_base_url=prefs.assistant_compatible_base_url,
            allow_local_http=self._allow_local_http,
        )
        return endpoint, api_key
