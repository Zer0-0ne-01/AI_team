import base64
import json
from io import BytesIO
from unittest.mock import patch

from app.integrations.github import GitHubRepositoryClient, RepositoryFetchError


def json_response(data):
    return BytesIO(json.dumps(data).encode("utf-8"))


def test_github_client_fetches_bounded_text_files_and_skips_secrets():
    blobs = {
        "readme": "Project overview",
        "source": "print('hello')",
    }

    def fake_urlopen(request, timeout):
        url = request.full_url
        if url.endswith("/repos/example/project"):
            return json_response({"default_branch": "main"})
        if "/git/trees/" in url:
            return json_response(
                {
                    "tree": [
                        {"path": "app.py", "type": "blob", "sha": "source", "size": 14},
                        {"path": ".env", "type": "blob", "sha": "secret", "size": 8},
                        {"path": "README.md", "type": "blob", "sha": "readme", "size": 16},
                        {"path": "private.pem", "type": "blob", "sha": "private", "size": 10},
                    ]
                }
            )
        sha = url.rsplit("/", 1)[-1]
        content = base64.b64encode(blobs[sha].encode("utf-8")).decode("ascii")
        return json_response({"encoding": "base64", "content": content})

    client = GitHubRepositoryClient(max_file_count=10)
    with patch("app.integrations.github.urlopen", side_effect=fake_urlopen):
        result = client.fetch("https://github.com/example/project")

    assert result.default_branch == "main"
    assert result.tree == ("app.py", ".env", "README.md", "private.pem")
    assert [(file.path, file.content) for file in result.files] == [
        ("README.md", "Project overview"),
        ("app.py", "print('hello')"),
    ]


def test_github_client_rejects_non_github_urls():
    client = GitHubRepositoryClient()

    try:
        client.fetch("https://github.com.evil.example/example/project")
    except RepositoryFetchError as error:
        assert error.code == "invalid_repository_url"
    else:
        raise AssertionError("Expected repository URL validation to fail")


def test_github_client_sends_optional_token():
    client = GitHubRepositoryClient(token="test-token")
    captured = []

    def fake_urlopen(request, timeout):
        captured.append(request)
        return json_response({"default_branch": "main"})

    with patch("app.integrations.github.urlopen", side_effect=fake_urlopen):
        client._get_json("https://api.github.com/repos/example/project")

    assert captured[0].get_header("Authorization") == "Bearer test-token"
