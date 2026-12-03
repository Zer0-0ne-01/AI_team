"""Tests for LLM stub behavior and retry/error mapping."""

import httpx
import pytest

from ai_team.config import Settings
from ai_team.infra.llm_client import LLMClient, LLMRateLimitError, LLMTimeoutError


def test_stub_provider_is_deterministic() -> None:
    client = LLMClient(Settings())
    assert client.complete([{"role": "user", "content": "hello"}]) == "Stub response"
    assert client.complete([]) == "Stub response"


def test_retries_429_and_returns_success(monkeypatch: pytest.MonkeyPatch) -> None:
    outcomes = [httpx.Response(429, request=httpx.Request("POST", "https://llm.test")), httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}, request=httpx.Request("POST", "https://llm.test"))]
    attempts = 0
    def fake_post(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return outcomes.pop(0)
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr("ai_team.infra.llm_client.time.sleep", lambda _: None)
    client = LLMClient(Settings(llm_provider="openai", llm_api_key="secret"))
    assert client.complete([]) == "ok"
    assert attempts == 2


def test_rate_limit_exhaustion_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: httpx.Response(429, request=httpx.Request("POST", "https://llm.test")))
    monkeypatch.setattr("ai_team.infra.llm_client.time.sleep", lambda _: None)
    client = LLMClient(Settings(llm_provider="openai", llm_api_key="secret"))
    with pytest.raises(LLMRateLimitError):
        client.complete([])
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.TimeoutException("late")))
    with pytest.raises(LLMTimeoutError):
        client.complete([])
