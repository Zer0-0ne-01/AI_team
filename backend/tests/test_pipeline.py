import json

import pytest
from fastapi.testclient import TestClient

from ai_team.agents.contracts import SearchResult
from app.agents import AnalystAgent, DeveloperAgent, ReviewerAgent
from app.config import Settings
from app.integrations.github import RepositoryFile, RepositorySnapshot
from app.main import create_app
from app.services.orchestrator import TaskOrchestrator


class DemoRepositoryClient:
    def fetch(self, repository_url):
        return RepositorySnapshot(
            default_branch="main",
            tree=("README.md",),
            files=(RepositoryFile(path="README.md", content="# Demo\n"),),
        )


class ScriptedLLM:
    def __init__(self):
        self.responses = iter([
            {
                "task_summary": "Document the demo",
                "repository_summary": "A minimal public repository",
                "relevant_files": [{"path": "README.md", "reason": "Repository entry point"}],
                "implementation_plan": ["Add contributor instructions"],
                "acceptance_criteria": ["A CONTRIBUTING.md file is added"],
                "risks": [],
            },
            {
                "summary": "Added contributor instructions",
                "changes": [{"path": "CONTRIBUTING.md", "content": "# Contributing\n\nRun tests before submitting.\n"}],
            },
            {
                "status": "approved",
                "summary": "The requested file was added",
                "issues": [],
                "required_changes": [],
            },
        ])

    def complete(self, messages):
        return json.dumps(next(self.responses))


@pytest.mark.parametrize("run_number", [1, 2])
def test_task_api_runs_agent_pipeline_and_returns_result(tmp_path, run_number):
    settings = Settings(database_path=tmp_path / f"tasks-{run_number}.sqlite3", cors_origins=())
    app = create_app(settings)
    llm = ScriptedLLM()
    search_source = SearchResult("Python docs", "https://docs.python.org/", "Python documentation")
    app.state.orchestrator = TaskOrchestrator(
        tasks=app.state.tasks,
        repositories=DemoRepositoryClient(),
        analyst=AnalystAgent(llm, searcher=lambda query: [search_source]),
        developer=DeveloperAgent(llm),
        reviewer=ReviewerAgent(llm),
        workspace_base_dir=tmp_path / f"workspaces-{run_number}",
    )

    with TestClient(app) as client:
        created = client.post(
            "/api/tasks",
            json={
                "repository_url": "https://github.com/octocat/Hello-World",
                "prompt": "Add a CONTRIBUTING.md file with a brief contribution guide.",
            },
        )
        task_id = created.json()["task_id"]
        status = client.get(f"/api/tasks/{task_id}")
        result_response = client.get(f"/api/tasks/{task_id}/result")

    result = result_response.json()
    assert created.status_code == 202
    assert status.json()["status"] == "completed"
    assert result["analysis"]["technical_sources"][0]["url"] == "https://docs.python.org/"
    assert result["development"]["changed_files"] == ["CONTRIBUTING.md"]
    assert "--- /dev/null" in result["development"]["diff"]
    assert result["review"]["status"] == "approved"
    assert list((tmp_path / f"workspaces-{run_number}").iterdir()) == []
