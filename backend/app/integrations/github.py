import base64
import json
import socket
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class RepositoryFile:
    path: str
    content: str


@dataclass(frozen=True)
class RepositorySnapshot:
    default_branch: str
    tree: tuple[str, ...]
    files: tuple[RepositoryFile, ...]


class RepositoryFetchError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class GitHubRepositoryClient:
    def __init__(
        self,
        timeout_seconds: float = 15,
        max_tree_entries: int = 5000,
        max_file_count: int = 12,
        max_file_bytes: int = 64 * 1024,
        max_total_file_bytes: int = 256 * 1024,
        token: str | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_tree_entries = max_tree_entries
        self.max_file_count = max_file_count
        self.max_file_bytes = max_file_bytes
        self.max_total_file_bytes = max_total_file_bytes
        self.token = token

    def fetch(self, repository_url: str) -> RepositorySnapshot:
        owner, repository = self._repository_parts(repository_url)
        base_url = f"https://api.github.com/repos/{quote(owner)}/{quote(repository)}"
        repository_data = self._get_json(base_url)
        default_branch = repository_data.get("default_branch")
        if not isinstance(default_branch, str) or not default_branch:
            raise RepositoryFetchError(
                "repository_invalid_response",
                "GitHub did not provide a default branch for this repository.",
            )

        tree_url = f"{base_url}/git/trees/{quote(default_branch, safe='')}?recursive=1"
        tree_data = self._get_json(tree_url)
        entries = tree_data.get("tree")
        if not isinstance(entries, list):
            raise RepositoryFetchError(
                "repository_invalid_response",
                "GitHub returned an invalid repository tree.",
            )

        entries = entries[: self.max_tree_entries]
        tree = tuple(
            entry["path"]
            for entry in entries
            if isinstance(entry, dict)
            and entry.get("type") == "blob"
            and isinstance(entry.get("path"), str)
        )
        files: list[RepositoryFile] = []
        total_bytes = 0
        candidates = sorted(
            (
                entry
                for entry in entries
                if isinstance(entry, dict)
                and entry.get("type") == "blob"
                and isinstance(entry.get("path"), str)
                and isinstance(entry.get("sha"), str)
                and self._is_safe_text_file(entry["path"])
                and isinstance(entry.get("size"), int)
                and entry["size"] <= self.max_file_bytes
            ),
            key=lambda entry: (self._file_priority(entry["path"]), entry["path"]),
        )

        for entry in candidates:
            if len(files) >= self.max_file_count:
                break
            if total_bytes + entry["size"] > self.max_total_file_bytes:
                continue
            blob = self._get_json(f"{base_url}/git/blobs/{quote(entry['sha'], safe='')}")
            if blob.get("encoding") != "base64" or not isinstance(blob.get("content"), str):
                continue
            try:
                encoded_content = "".join(blob["content"].split())
                content_bytes = base64.b64decode(encoded_content, validate=True)
                content = content_bytes.decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                continue
            if (
                len(content_bytes) > self.max_file_bytes
                or total_bytes + len(content_bytes) > self.max_total_file_bytes
            ):
                continue
            files.append(RepositoryFile(path=entry["path"], content=content))
            total_bytes += len(content_bytes)

        return RepositorySnapshot(default_branch=default_branch, tree=tree, files=tuple(files))

    def _get_json(self, url: str) -> dict[str, object]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "AI-Team-MVP",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read(8 * 1024 * 1024 + 1)
            if len(body) > 8 * 1024 * 1024:
                raise RepositoryFetchError(
                    "repository_response_too_large",
                    "GitHub returned a response that exceeds the configured limit.",
                )
            data = json.loads(body)
        except HTTPError as error:
            if error.code == 404:
                raise RepositoryFetchError(
                    "repository_unavailable",
                    "The GitHub repository or one of its files was not found or is not public.",
                ) from error
            if (
                error.code == 403
                and error.headers is not None
                and error.headers.get("X-RateLimit-Remaining") == "0"
            ):
                raise RepositoryFetchError(
                    "github_rate_limited",
                    "GitHub API rate limit reached. Try again later.",
                ) from error
            raise RepositoryFetchError(
                "github_request_failed",
                f"GitHub API request failed with status {error.code}.",
            ) from error
        except (TimeoutError, socket.timeout) as error:
            raise RepositoryFetchError(
                "repository_timeout",
                "Timed out while fetching repository data from GitHub.",
            ) from error
        except URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise RepositoryFetchError(
                    "repository_timeout",
                    "Timed out while fetching repository data from GitHub.",
                ) from error
            raise RepositoryFetchError(
                "github_unavailable",
                "Could not connect to the GitHub API.",
            ) from error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise RepositoryFetchError(
                "repository_invalid_response",
                "GitHub returned invalid JSON.",
            ) from error

        if not isinstance(data, dict):
            raise RepositoryFetchError(
                "repository_invalid_response",
                "GitHub returned an unexpected response.",
            )
        return data

    @staticmethod
    def _repository_parts(repository_url: str) -> tuple[str, str]:
        parsed = urlsplit(repository_url)
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        try:
            invalid_authority = (
                parsed.username is not None
                or parsed.password is not None
                or parsed.port is not None
            )
        except ValueError:
            invalid_authority = True
        if (
            parsed.scheme != "https"
            or parsed.hostname != "github.com"
            or invalid_authority
            or parsed.query
            or parsed.fragment
            or len(parts) != 2
        ):
            raise RepositoryFetchError(
                "invalid_repository_url",
                "A public GitHub repository URL is required.",
            )
        repository = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
        if not parts[0] or not repository or not all(
            character.isascii() and (character.isalnum() or character in "._-")
            for character in parts[0] + repository
        ):
            raise RepositoryFetchError(
                "invalid_repository_url",
                "A public GitHub repository URL is required.",
            )
        return parts[0], repository

    @staticmethod
    def _is_safe_text_file(path: str) -> bool:
        parts = path.replace("\\", "/").split("/")
        name = parts[-1].lower()
        if any(part.lower().startswith(".env") for part in parts):
            return False
        if name in {"id_rsa", "id_ed25519", "credentials", "secrets"}:
            return False
        if name.endswith((".pem", ".key", ".p12", ".pfx", ".der", ".crt", ".cer")):
            return False
        return True

    @staticmethod
    def _file_priority(path: str) -> int:
        name = path.rsplit("/", 1)[-1].lower()
        if name.startswith("readme"):
            return 0
        if name in {
            "pyproject.toml",
            "package.json",
            "requirements.txt",
            "cargo.toml",
            "go.mod",
            "pom.xml",
            "setup.cfg",
            "tsconfig.json",
        }:
            return 1
        if any(part.lower() in {"test", "tests", "__tests__"} for part in path.split("/")):
            return 3
        return 2
