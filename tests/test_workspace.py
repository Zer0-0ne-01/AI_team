"""Tests for workspace lifecycle, patching, diffs, and path safety."""

import pytest

from ai_team.agents.contracts import RepoSnapshot
from ai_team.infra.workspace import Workspace, WorkspaceError


def test_init_patch_diff_and_cleanup(tmp_path) -> None:
    workspace = Workspace("task-1", str(tmp_path))
    workspace.init_from_snapshot(RepoSnapshot(files={"src/a.py": "old\n"}))
    assert (workspace.original_dir / "src/a.py").read_text() == "old\n"
    workspace.apply_patch("src/a.py", "new\n")
    workspace.apply_patch("new.txt", "added\n")
    assert workspace.list_changed_files() == ["new.txt", "src/a.py"]
    diff = workspace.get_diff()
    assert "-old" in diff and "+new" in diff and "new.txt" in diff
    workspace.cleanup()
    assert not workspace.root.exists()


def test_apply_unified_diff(tmp_path) -> None:
    workspace = Workspace("task-2", str(tmp_path))
    workspace.init_from_snapshot(RepoSnapshot(files={"a.txt": "one\ntwo\n"}))
    workspace.apply_unified_diff("--- a/a.txt\n+++ b/a.txt\n@@ -1,2 +1,2 @@\n one\n-two\n+changed\n")
    assert (workspace.modified_dir / "a.txt").read_text() == "one\nchanged\n"
    assert "-two" in workspace.get_diff()


@pytest.mark.parametrize("path", ["../escape", "/absolute", "a/../../escape", "a\\..\\escape"])
def test_path_traversal_is_rejected(tmp_path, path: str) -> None:
    workspace = Workspace("task-3", str(tmp_path))
    with pytest.raises(WorkspaceError):
        workspace.apply_patch(path, "bad")


def test_unified_diff_path_traversal_is_rejected(tmp_path) -> None:
    workspace = Workspace("task-4", str(tmp_path))
    with pytest.raises(WorkspaceError):
        workspace.apply_unified_diff("--- a/../../outside\n+++ b/../../outside\n@@ -1 +1 @@\n-a\n+b\n")
