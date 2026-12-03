"""Tests for filtering and context limits in the GitHub adapter."""

import base64

import httpx
import pytest

from ai_team.agents.contracts import RepoInfo
from ai_team.infra.repo_adapter import MAX_FILE_SIZE_BYTES, RepoAdapter


def test_fetch_filters_secrets_binaries_and_large_files(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = ["src/app.py", ".env", "secret.pem", "node_modules/pkg/a.js", "img.png", "big.txt"]
    blobs = [{"path": path, "type": "blob", "size": MAX_FILE_SIZE_BYTES + 1 if path == "big.txt" else 8, "sha": path} for path in paths]
    requests: list[str] = []

    class Client:
        def __init__(self, **kwargs: object) -> None: ...
        def __enter__(self) -> "Client": return self
        def __exit__(self, *args: object) -> None: ...
        def get(self, url: str, **kwargs: object) -> httpx.Response:
            requests.append(url)
            if "/git/trees/" in url:
                return httpx.Response(200, json={"tree": blobs, "truncated": False}, request=httpx.Request("GET", url))
            return httpx.Response(200, json={"encoding": "base64", "content": base64.b64encode(b"print(1)\n").decode()}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "Client", Client)
    snapshot = RepoAdapter().fetch_repo_tree(RepoInfo("o", "r", "main"))
    assert list(snapshot.files) == ["src/app.py"]
    assert set(snapshot.skipped) == set(paths[1:])
    assert len(requests) == 2


def test_total_context_limit_truncates(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = ["a.txt", "b.txt"]
    class Client:
        def __init__(self, **kwargs: object) -> None: ...
        def __enter__(self) -> "Client": return self
        def __exit__(self, *args: object) -> None: ...
        def get(self, url: str, **kwargs: object) -> httpx.Response:
            if "/git/trees/" in url:
                return httpx.Response(200, json={"tree": [{"path": p, "type": "blob", "size": 1} for p in paths]}, request=httpx.Request("GET", url))
            return httpx.Response(200, json={"encoding": "base64", "content": base64.b64encode(b"x" * 1_100_000).decode()}, request=httpx.Request("GET", url))

    from ai_team.infra import repo_adapter
    monkeypatch.setattr(repo_adapter, "MAX_TOTAL_CONTEXT_BYTES", 1_500_000)
    monkeypatch.setattr(repo_adapter, "MAX_FILE_SIZE_BYTES", 1_200_000)
    monkeypatch.setattr(httpx, "Client", Client)
    snapshot = RepoAdapter().fetch_repo_tree(RepoInfo("o", "r", "main"))
    assert snapshot.truncated
    assert len(snapshot.files) == 1
    assert snapshot.skipped == ["b.txt"]
