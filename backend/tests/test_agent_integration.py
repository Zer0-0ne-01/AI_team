import json

import pytest
from pydantic import ValidationError

from ai_team.agents.contracts import SearchResult
from ai_team.agents.contracts import RepoSnapshot
from ai_team.infra.workspace import Workspace
from app.agents import AgentResponseError, AnalystAgent, DeveloperAgent, ReviewerAgent
from app.integrations.github import RepositoryFile, RepositorySnapshot
from app.schemas import AnalysisResult, DevelopmentResult, ReviewStatus


class RecordingLLM:
    def __init__(self, response):
        self.response = response
        self.messages = []

    def complete(self, messages):
        self.messages.append(messages)
        return self.response


def test_analyst_receives_search_context_and_preserves_source_links():
    llm = RecordingLLM(json.dumps({
        "task_summary": "Use a public API",
        "repository_summary": "A small application",
        "relevant_files": [{"path": "README.md", "reason": "Project overview"}],
        "implementation_plan": ["Inspect the API client"],
        "acceptance_criteria": ["Handle provider failures"],
        "risks": [],
    }))
    source = SearchResult("Provider guide", "https://docs.example/api", "API usage")
    agent = AnalystAgent(llm, searcher=lambda query: [source])
    repository = RepositorySnapshot(
        default_branch="main",
        tree=("README.md",),
        files=(RepositoryFile(path="README.md", content="Example"),),
    )

    result = agent.analyze("Use the provider API", repository)

    sent = json.loads(llm.messages[0][1]["content"])
    assert sent["technical_context"] == [{
        "title": "Provider guide",
        "url": "https://docs.example/api",
        "snippet": "API usage",
    }]
    system_prompt = llm.messages[0][0]["content"]
    assert "implementation_plan (array of strings)" in system_prompt
    assert (
        '"relevant_files":[{"path":"src/example.py","reason":"Contains the relevant logic"}]'
        in system_prompt
    )
    assert result.technical_sources[0].url == "https://docs.example/api"


def test_reviewer_parses_the_shared_review_contract():
    llm = RecordingLLM(json.dumps({
        "status": "approved",
        "summary": "Acceptance criteria are met",
        "issues": [],
        "required_changes": [],
    }))
    agent = ReviewerAgent(llm)
    analysis = AnalysisResult(task_summary="Add a feature", repository_summary="Example")
    development = DevelopmentResult(summary="Implemented", diff="diff")

    result = agent.review("Add a feature", analysis, development, None)

    assert result.status == ReviewStatus.APPROVED
    assert json.loads(llm.messages[0][1]["content"])["development"]["diff"] == "diff"


def test_reviewer_rejects_malformed_responses():
    llm = RecordingLLM('{"status":"looks_good","summary":"ok"}')
    agent = ReviewerAgent(llm)
    analysis = AnalysisResult(task_summary="Add a feature", repository_summary="Example")
    development = DevelopmentResult(summary="Implemented", diff="diff")

    with pytest.raises(ValidationError):
        agent.review("Add a feature", analysis, development, None)


def test_developer_applies_changes_and_deletions_only_in_task_workspace(tmp_path):
    llm = RecordingLLM(json.dumps({
        "summary": "Added the new implementation and removed the obsolete module",
        "changes": [{"path": "new.py", "content": "value = 1\n"}],
        "delete_files": ["old.py"],
    }))
    agent = DeveloperAgent(llm)
    analysis = AnalysisResult(task_summary="Replace old module", repository_summary="Example")
    repository = RepositorySnapshot(
        default_branch="main",
        tree=("old.py",),
        files=(RepositoryFile(path="old.py", content="value = 0\n"),),
    )
    workspace = Workspace("developer-isolation", str(tmp_path))
    workspace.init_from_snapshot(RepoSnapshot(files={"old.py": "value = 0\n"}))

    result = agent.develop(
        "Replace old module",
        analysis,
        repository,
        None,
        workspace=workspace,
    )

    assert result.changed_files == ["new.py", "old.py"]
    assert "--- /dev/null\n+++ b/new.py" in result.diff
    assert "--- a/old.py\n+++ /dev/null" in result.diff
    assert workspace.read_files() == {"new.py": "value = 1\n"}
    assert (workspace.original_dir / "old.py").read_text(encoding="utf-8") == "value = 0\n"
    workspace.cleanup()


def test_developer_rejects_deleting_missing_files(tmp_path):
    llm = RecordingLLM(json.dumps({
        "summary": "Remove a missing file",
        "changes": [],
        "delete_files": ["missing.py"],
    }))
    agent = DeveloperAgent(llm)
    analysis = AnalysisResult(task_summary="Remove a file", repository_summary="Example")
    repository = RepositorySnapshot(default_branch="main", tree=(), files=())
    workspace = Workspace("developer-missing-delete", str(tmp_path))
    workspace.init_from_snapshot(RepoSnapshot())

    with pytest.raises(AgentResponseError, match="invalid workspace change"):
        agent.develop("Remove a file", analysis, repository, None, workspace=workspace)

    workspace.cleanup()
