"""Tests for graceful search behavior."""

import httpx
import pytest

from ai_team.config import Settings
from ai_team.infra.search import search


def test_none_provider_returns_empty() -> None:
    assert search("python", settings=Settings(search_provider="none")) == []


def test_provider_error_returns_empty_without_raising(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "get", fail)
    assert search("python", settings=Settings(search_provider="duckduckgo")) == []
