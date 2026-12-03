"""Bounded GitHub repository tree and text-file adapter."""

from __future__ import annotations

import base64
import logging
import mimetypes
import re
from pathlib import PurePosixPath

import httpx

from ai_team.agents.contracts import FileNode, RepoInfo, RepoSnapshot

logger = logging.getLogger(__name__)
MAX_FILE_SIZE_BYTES = 100_000
MAX_TOTAL_CONTEXT_BYTES = 2_000_000
_EXCLUDED_DIRS = {"node_modules", ".git", "venv", ".venv", "dist", "build"}
_SECRET_NAMES = {".env"}
_SECRET_SUFFIXES = {".pem", ".key"}
_BINARY_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".bin", ".exe", ".dll", ".so", ".woff", ".woff2", ".ttf", ".mp3", ".mp4"}


class RepoAdapterError(Exception):
    """GitHub repository content retrieval failed."""


class RepoAdapter:
    """Fetch a repository tree and bounded, non-secret UTF-8 files."""

    def __init__(self, token: str | None = None) -> None:
        """Initialize the adapter; credentials are held only for API headers."""
        self._token = token

    def fetch_repo_tree(self, repo: RepoInfo) -> RepoSnapshot:
        """Fetch repository tree and eligible text contents within context limits."""
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        base = f"https://api.github.com/repos/{repo.owner}/{repo.name}"
        try:
            with httpx.Client(headers=headers, timeout=30.0, follow_redirects=False) as client:
                tree_response = client.get(f"{base}/git/trees/{repo.default_branch}", params={"recursive": "1"})
                _raise_for_status(tree_response)
                tree_payload = tree_response.json()
                if not isinstance(tree_payload, dict) or not isinstance(tree_payload.get("tree"), list):
                    raise RepoAdapterError("GitHub returned an invalid tree")
                nodes: list[FileNode] = []
                entries = tree_payload["tree"]
                for entry in entries:
                    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                        continue
                    kind = str(entry.get("type", "blob"))
                    nodes.append(FileNode(entry["path"], kind, int(entry.get("size", 0) or 0), str(entry.get("sha", ""))))

                files: dict[str, str] = {}
                skipped: list[str] = []
                total = 0
                truncated = bool(tree_payload.get("truncated", False))
                for node in nodes:
                    if node.type != "blob":
                        continue
                    reason = _skip_reason(node.path, node.size)
                    if reason:
                        skipped.append(node.path)
                        continue
                    if node.size > MAX_TOTAL_CONTEXT_BYTES - total:
                        truncated = True
                        skipped.append(node.path)
                        continue
                    response = client.get(f"{base}/contents/{_quote_path(node.path)}", params={"ref": repo.default_branch})
                    if response.status_code in (404, 422):
                        skipped.append(node.path)
                        continue
                    _raise_for_status(response)
                    payload = response.json()
                    text, byte_size = _decode_content(payload, node.path)
                    if text is None:
                        skipped.append(node.path)
                        continue
                    if byte_size > MAX_TOTAL_CONTEXT_BYTES - total:
                        truncated = True
                        skipped.append(node.path)
                        continue
                    files[node.path] = text
                    total += byte_size
                logger.info("Fetched %d files from %s (%d skipped)", len(files), repo.full_name, len(skipped))
                return RepoSnapshot(tree=nodes, files=files, truncated=truncated, skipped=skipped)
        except httpx.TimeoutException as exc:
            raise RepoAdapterError("GitHub request timed out") from exc
        except httpx.HTTPError as exc:
            raise RepoAdapterError("GitHub repository request failed") from exc
        except (ValueError, TypeError) as exc:
            raise RepoAdapterError("GitHub returned malformed repository data") from exc


def _skip_reason(path: str, size: int) -> str | None:
    """Return whether an untrusted repository path should be excluded."""
    normalized = path.replace("\\", "/")
    parts = PurePosixPath(normalized).parts
    name = parts[-1].lower() if parts else ""
    if any(part.lower() in _EXCLUDED_DIRS for part in parts):
        return "excluded directory"
    if name in _SECRET_NAMES or name.endswith(tuple(_SECRET_SUFFIXES)):
        return "secret-like filename"
    if size < 0 or size > MAX_FILE_SIZE_BYTES:
        return "file size limit"
    suffix = PurePosixPath(name).suffix
    mime, _ = mimetypes.guess_type(name)
    if suffix in _BINARY_EXTENSIONS or (mime and not (mime.startswith("text/") or suffix in {".pyc", ".json"})):
        return "binary or non-text file"
    return None


def _quote_path(path: str) -> str:
    """Percent-encode each path segment for GitHub contents endpoints."""
    from urllib.parse import quote

    return "/".join(quote(part, safe="") for part in path.split("/"))


def _decode_content(payload: object, path: str) -> tuple[str | None, int]:
    """Decode GitHub's base64 content response, rejecting binary/invalid data."""
    if not isinstance(payload, dict) or payload.get("encoding") != "base64" or not isinstance(payload.get("content"), str):
        return None, 0
    try:
        raw = base64.b64decode(re.sub(r"\s+", "", payload["content"]), validate=True)
        if len(raw) > MAX_FILE_SIZE_BYTES or b"\x00" in raw:
            return None, len(raw)
        decoded = raw.decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None, 0
    return decoded, len(raw)


def _raise_for_status(response: httpx.Response) -> None:
    """Raise a typed status error even when a mock response lacks a request."""
    if response.status_code >= 400:
        request = response.request if response.request is not None else httpx.Request("GET", "https://api.github.com")
        raise httpx.HTTPStatusError(
            f"HTTP {response.status_code}", request=request, response=response
        )
