import json

import pytest

from app.config import Settings
from app.integrations.llm import LLMClient, LLMProviderError


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self, _limit):
        return self.body


def test_openai_compatible_client_sends_messages_and_parses_text(monkeypatch, tmp_path):
    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse(
            json.dumps(
                {"choices": [{"message": {"content": '{"task_summary":"ok"}'}}]}
            ).encode()
        )

    monkeypatch.setattr("app.integrations.llm.urlopen", fake_urlopen)
    client = LLMClient(
        Settings(
            database_path=tmp_path / "tasks.sqlite3",
            cors_origins=(),
            llm_api_key="test-key",
            llm_model="test-model",
            llm_base_url="https://llm.example/v1",
            llm_timeout_seconds=12,
        )
    )

    result = client.complete([{"role": "user", "content": "Analyze"}])

    request, timeout = requests[0]
    assert result == '{"task_summary":"ok"}'
    assert request.full_url == "https://llm.example/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer test-key"
    assert json.loads(request.data)["model"] == "test-model"
    assert timeout == 12


def test_anthropic_client_maps_system_prompt_and_response(monkeypatch, tmp_path):
    captured = []

    def fake_urlopen(request, timeout):
        captured.append(request)
        return FakeResponse(
            json.dumps({"content": [{"type": "text", "text": '{"status":"approved"}'}]}).encode()
        )

    monkeypatch.setattr("app.integrations.llm.urlopen", fake_urlopen)
    client = LLMClient(
        Settings(
            database_path=tmp_path / "tasks.sqlite3",
            cors_origins=(),
            llm_provider="anthropic",
            llm_api_key="test-key",
        )
    )

    result = client.complete(
        [
            {"role": "system", "content": "Review"},
            {"role": "user", "content": "Diff"},
        ]
    )

    request = captured[0]
    payload = json.loads(request.data)
    assert result == '{"status":"approved"}'
    assert request.full_url == "https://api.anthropic.com/v1/messages"
    assert request.get_header("X-api-key") == "test-key"
    assert payload["system"] == "Review"
    assert payload["messages"] == [{"role": "user", "content": "Diff"}]


def test_missing_provider_credentials_fail_explicitly(tmp_path):
    client = LLMClient(
        Settings(database_path=tmp_path / "tasks.sqlite3", cors_origins=())
    )

    with pytest.raises(LLMProviderError, match="LLM_API_KEY"):
        client.complete([{"role": "user", "content": "Analyze"}])
