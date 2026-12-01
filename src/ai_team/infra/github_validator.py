"""Validate GitHub repository URLs and resolve public repository metadata."""

from __future__ import annotations

import logging
import re
from urllib.parse import urlsplit

import httpx

from ai_team.agents.contracts import RepoInfo

logger = logging.getLogger(__name__)


class GitHubValidationError(Exception):
    """Base exception for repository validation failures."""


class InvalidGitHubURL(GitHubValidationError):
    """The input is not a well-formed HTTPS GitHub repository URL."""


class RepoNotFound(GitHubValidationError):
    """The public repository does not exist or is not accessible."""


class PrivateRepoUnsupported(GitHubValidationError):
    """The repository is private; private repositories are out of MVP scope."""


class GitHubAPIError(GitHubValidationError):
    """GitHub returned an unexpected response or could not be reached."""


_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")


def validate_github_url(url: str, *, token: str | None = None, timeout: float = 15.0) -> RepoInfo:
    """Validate a public HTTPS GitHub URL and resolve its default branch."""
    if not isinstance(url, str):
        raise InvalidGitHubURL("Repository URL must be a string")
    parsed = urlsplit(url.strip())
    path = parsed.path.strip("/").split("/")
    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname is None
        or parsed.hostname.lower() != "github.com"
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or len(path) != 2
        or not all(_SEGMENT.fullmatch(part) and part not in {".", ".."} for part in path)
    ):
        raise InvalidGitHubURL("Expected https://github.com/{owner}/{repo}")
    owner, repository = path
    if repository.endswith(".git"):
        repository = repository[:-4]
    if not repository:
        raise InvalidGitHubURL("Repository name cannot be empty")

    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    endpoint = f"https://api.github.com/repos/{owner}/{repository}"
    try:
        response = httpx.get(endpoint, headers=headers, timeout=timeout, follow_redirects=False)
    except httpx.TimeoutException as exc:
        raise GitHubAPIError("GitHub API request timed out") from exc
    except httpx.HTTPError as exc:
        raise GitHubAPIError("GitHub API request failed") from exc
    if response.status_code == 404:
        raise RepoNotFound(f"Repository {owner}/{repository} was not found")
    if response.status_code == 403:
        payload = _json_object(response)
        if payload.get("message", "").lower().find("private") >= 0:
            raise PrivateRepoUnsupported("Private repositories are not supported")
    if response.status_code >= 500 or response.status_code not in {200}:
        raise GitHubAPIError(f"GitHub API returned HTTP {response.status_code}")
    payload = _json_object(response)
    if payload.get("private") is True:
        raise PrivateRepoUnsupported("Private repositories are not supported")
    default_branch = payload.get("default_branch")
    if not isinstance(default_branch, str) or not default_branch:
        raise GitHubAPIError("GitHub response did not include a default branch")
    logger.info("Validated public GitHub repository %s/%s", owner, repository)
    return RepoInfo(owner=owner, name=repository, default_branch=default_branch, url=f"https://github.com/{owner}/{repository}")


def _json_object(response: httpx.Response) -> dict[str, object]:
    """Decode an API response as a JSON object or raise a typed error."""
    try:
        payload = response.json()
    except ValueError as exc:
        raise GitHubAPIError("GitHub API returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise GitHubAPIError("GitHub API returned an unexpected payload")
    return payload
