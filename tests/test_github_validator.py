"""Tests for GitHub URL validation and metadata retrieval."""

import httpx
import pytest

from ai_team.agents.contracts import RepoInfo
from ai_team.infra.github_validator import InvalidGitHubURL, RepoNotFound, validate_github_url


def test_valid_url_resolves_default_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        assert url.endswith("repos/octo/project")
        return httpx.Response(200, json={"private": False, "default_branch": "main"})

    monkeypatch.setattr(httpx, "get", fake_get)
    assert validate_github_url("https://github.com/octo/project") == RepoInfo("octo", "project", "main", "https://github.com/octo/project")


@pytest.mark.parametrize("url", ["http://github.com/o/r", "https://github.com.evil.test/o/r", "https://example.com/o/r"])
def test_rejects_invalid_domain_or_scheme(url: str) -> None:
    with pytest.raises(InvalidGitHubURL):
        validate_github_url(url)


def test_rejects_malformed_path_and_missing_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(InvalidGitHubURL):
        validate_github_url("https://github.com/o/r/issues")
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: httpx.Response(404))
    with pytest.raises(RepoNotFound):
        validate_github_url("https://github.com/o/r")
