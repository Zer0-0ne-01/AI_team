"""Shared, dependency-light data contracts for agents and integrations."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class RepoInfo:
    """Identity and default branch of a public GitHub repository."""

    owner: str
    name: str
    default_branch: str
    url: str = ""

    @property
    def full_name(self) -> str:
        """Return the canonical owner/name repository identifier."""
        return f"{self.owner}/{self.name}"


@dataclass(frozen=True, slots=True)
class FileNode:
    """A path and GitHub tree metadata entry."""

    path: str
    type: str
    size: int = 0
    sha: str = ""


@dataclass(frozen=True, slots=True)
class FileContent:
    """UTF-8 source content associated with a repository-relative path."""

    path: str
    content: str
    size: int = 0


@dataclass(frozen=True, slots=True)
class RepoSnapshot:
    """Repository tree and bounded source context fetched from GitHub."""

    tree: list[FileNode] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    truncated: bool = False
    skipped: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class SearchResult:
    """A web search result with its source URL."""

    title: str
    url: str
    snippet: str = ""
