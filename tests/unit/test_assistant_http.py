"""Provider request shaping against a local fake HTTP transport."""

from kara.domain.assistant import AssistantEndpoint
from kara.infrastructure.assistant.http import complete, probe_connection


class _FakeTransport:
    def __init__(self, payload: bytes, status: int = 200) -> None:
        self.payload = payload
        self.status = status
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def request(self, method, url, headers, body, timeout):
        del body, timeout
        self.calls.append((method, url, headers))
        return self.status, self.payload


def test_openai_compatible_completion_reads_choice_text() -> None:
    transport = _FakeTransport(
        b'{"choices":[{"message":{"content":"  \\u0633\\u0644\\u0627\\u0645  "}}]}'
    )
    endpoint = AssistantEndpoint("gapgpt", "gpt-4o", "https://api.gapgpt.ir/v1")
    text = complete(transport, endpoint, "secret-key", "system", "hello")
    assert text == "سلام"
    assert transport.calls[0][1].endswith("/chat/completions")
    assert "secret-key" in transport.calls[0][2]["Authorization"]


def test_connection_probe_uses_a_tiny_prompt() -> None:
    transport = _FakeTransport(b'{"choices":[{"message":{"content":"OK"}}]}')
    endpoint = AssistantEndpoint("openai", "gpt-4o-mini", "https://api.openai.com/v1")
    assert probe_connection(transport, endpoint, "secret-key") == "اتصال برقرار شد."
