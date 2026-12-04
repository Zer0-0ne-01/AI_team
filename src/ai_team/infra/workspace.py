"""Isolated local repository workspace with safe patch and diff operations."""

from __future__ import annotations

import difflib
import logging
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Mapping

from ai_team.agents.contracts import RepoSnapshot

logger = logging.getLogger(__name__)


class WorkspaceError(Exception):
    """Workspace operation failed or attempted to escape its root."""


class Workspace:
    """Maintain original/modified repository trees under a task-scoped directory."""

    def __init__(self, task_id: str, base_dir: str = "workspaces") -> None:
        """Create an isolated workspace and reject unsafe task identifiers."""
        if not task_id or task_id in {".", ".."} or Path(task_id).name != task_id or any(c in task_id for c in "/\\"):
            raise WorkspaceError("task_id must be a single safe path component")
        base = Path(base_dir).resolve()
        self.root = (base / task_id).resolve()
        if not self.root.is_relative_to(base):
            raise WorkspaceError("Workspace path escapes base directory")
        self.original_dir = self.root / "original"
        self.modified_dir = self.root / "modified"
        self.original_dir.mkdir(parents=True, exist_ok=True)
        self.modified_dir.mkdir(parents=True, exist_ok=True)

    def init_from_snapshot(self, snapshot: RepoSnapshot) -> None:
        """Populate original and modified copies from a fetched snapshot."""
        for directory in (self.original_dir, self.modified_dir):
            if directory.exists():
                shutil.rmtree(directory)
            directory.mkdir(parents=True)
        for path, content in snapshot.files.items():
            target_original = self._safe_path(self.original_dir, path)
            target_modified = self._safe_path(self.modified_dir, path)
            target_original.parent.mkdir(parents=True, exist_ok=True)
            target_modified.parent.mkdir(parents=True, exist_ok=True)
            target_original.write_text(content, encoding="utf-8", newline="")
            target_modified.write_text(content, encoding="utf-8", newline="")

    def apply_patch(self, path: str, content: str) -> None:
        """Write complete UTF-8 content to a repository-relative modified file."""
        if not isinstance(content, str):
            raise TypeError("content must be a string")
        target = self._safe_path(self.modified_dir, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="")

    def delete_file(self, path: str) -> None:
        """Delete a repository-relative file from the modified worktree."""
        target = self._safe_path(self.modified_dir, path)
        if not target.is_file():
            raise WorkspaceError(f"Cannot delete missing file: {path}")
        target.unlink()
        parent = target.parent
        while parent != self.modified_dir and parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent

    def read_files(self) -> dict[str, str]:
        """Read the current modified worktree for an agent revision."""
        return {
            path.relative_to(self.modified_dir).as_posix(): path.read_text(encoding="utf-8")
            for path in self.modified_dir.rglob("*")
            if path.is_file()
        }

    def apply_unified_diff(self, patch: str) -> None:
        """Apply a unified diff atomically after validating all target paths."""
        if not isinstance(patch, str):
            raise TypeError("patch must be a string")
        lines = patch.splitlines(keepends=True)
        hunks: list[tuple[str, list[str]]] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if not line.startswith("--- "):
                i += 1
                continue
            if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
                raise WorkspaceError("Malformed unified diff file header")
            old_name = _diff_name(line[4:])
            new_name = _diff_name(lines[i + 1][4:])
            if old_name != new_name or old_name == "/dev/null":
                raise WorkspaceError("Only in-place edits of existing files are supported")
            self._safe_path(self.modified_dir, new_name)
            block = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and not lines[i].startswith("--- "):
                block.append(lines[i])
                i += 1
            hunks.append((new_name, block))
        if not hunks:
            raise WorkspaceError("No file changes found in unified diff")
        updated: list[tuple[Path, str]] = []
        for relpath, block in hunks:
            target = self._safe_path(self.modified_dir, relpath)
            if not target.is_file():
                raise WorkspaceError(f"Cannot patch missing file: {relpath}")
            original = target.read_text(encoding="utf-8").splitlines(keepends=True)
            try:
                new_text = _apply_hunks(original, block[2:])
            except ValueError as exc:
                raise WorkspaceError(f"Could not apply patch to {relpath}: {exc}") from exc
            updated.append((target, "".join(new_text)))
        for target, text in updated:
            target.write_text(text, encoding="utf-8", newline="")

    def get_diff(self) -> str:
        """Return a unified diff between original and modified worktrees."""
        changed = self.list_changed_files()
        chunks: list[str] = []
        for relpath in changed:
            old_path = self._safe_path(self.original_dir, relpath)
            new_path = self._safe_path(self.modified_dir, relpath)
            old_exists = old_path.is_file()
            new_exists = new_path.is_file()
            old = old_path.read_text(encoding="utf-8").splitlines(keepends=True) if old_exists else []
            new = new_path.read_text(encoding="utf-8").splitlines(keepends=True) if new_exists else []
            fromfile = f"a/{relpath}" if old_exists else "/dev/null"
            tofile = f"b/{relpath}" if new_exists else "/dev/null"
            chunks.extend(difflib.unified_diff(old, new, fromfile=fromfile, tofile=tofile))
        return "".join(chunks)

    def list_changed_files(self) -> list[str]:
        """List added, modified, and deleted repository-relative paths."""
        paths: set[str] = set()
        for base in (self.original_dir, self.modified_dir):
            if base.exists():
                paths.update(path.relative_to(base).as_posix() for path in base.rglob("*") if path.is_file())
        changed: list[str] = []
        for relpath in sorted(paths):
            old, new = self._safe_path(self.original_dir, relpath), self._safe_path(self.modified_dir, relpath)
            if not old.exists() or not new.exists() or old.read_bytes() != new.read_bytes():
                changed.append(relpath)
        return changed

    def cleanup(self) -> None:
        """Remove this task's workspace tree."""
        if self.root.exists():
            shutil.rmtree(self.root)
        logger.info("Removed workspace %s", self.root)

    @staticmethod
    def _safe_path(base: Path, relative_path: str) -> Path:
        """Resolve a repository path and guarantee it remains inside its tree."""
        if not relative_path or "\x00" in relative_path or "\\" in relative_path:
            raise WorkspaceError("Invalid repository-relative path")
        pure = PurePosixPath(relative_path)
        if pure.is_absolute() or any(part in {"", ".", ".."} for part in pure.parts):
            raise WorkspaceError("Path traversal is not allowed")
        target = (base / Path(*pure.parts)).resolve()
        if not target.is_relative_to(base.resolve()):
            raise WorkspaceError("Path escapes workspace")
        return target


def _diff_name(header: str) -> str:
    """Extract a filename from a unified diff header."""
    value = header.rstrip("\r\n").split("\t", 1)[0].split(" ", 1)[0]
    if value.startswith(("a/", "b/")):
        value = value[2:]
    return value


def _apply_hunks(source: list[str], lines: list[str]) -> list[str]:
    """Apply standard unified diff hunks with strict context checking."""
    output: list[str] = []
    source_pos = 0
    i = 0
    while i < len(lines):
        header = lines[i]
        if not header.startswith("@@"):
            if header.startswith(("\\ No newline", "index ", "new file mode ", "deleted file mode ")):
                i += 1
                continue
            raise ValueError(f"Unexpected patch line: {header.rstrip()}")
        match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", header)
        if not match:
            raise ValueError("Malformed hunk header")
        start = max(int(match.group(1)) - 1, 0)
        if start < source_pos:
            raise ValueError("Overlapping or out-of-order hunks")
        output.extend(source[source_pos:start])
        source_pos = start
        i += 1
        while i < len(lines) and not lines[i].startswith("@@"):
            line = lines[i]
            if line.startswith("\\ No newline"):
                i += 1
                continue
            if not line or line[0] not in " +-":
                raise ValueError("Malformed hunk line")
            text = line[1:]
            if line[0] == " ":
                if source_pos >= len(source) or source[source_pos] != text:
                    raise ValueError("Context does not match source")
                output.append(source[source_pos])
                source_pos += 1
            elif line[0] == "-":
                if source_pos >= len(source) or source[source_pos] != text:
                    raise ValueError("Removed line does not match source")
                source_pos += 1
            else:
                output.append(text)
            i += 1
    output.extend(source[source_pos:])
    return output
