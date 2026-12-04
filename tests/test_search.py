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


def test_duckduckgo_results_keep_source_links(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://api.duckduckgo.com/")
    response = httpx.Response(
        200,
        json={
            "AbstractURL": "https://docs.example/python",
            "Heading": "Python docs",
            "AbstractText": "Reference documentation",
            "RelatedTopics": [{"Text": "Language guide", "FirstURL": "https://guide.example/"}],
        },
        request=request,
    )
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: response)

    results = search("python documentation", settings=Settings(search_provider="duckduckgo"))

    assert [(item.title, item.url) for item in results] == [
        ("Python docs", "https://docs.example/python"),
        ("Language guide", "https://guide.example/"),
    ]
