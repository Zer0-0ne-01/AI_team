from app.database import Database
from app.integrations.github import RepositoryFile, RepositorySnapshot
from app.integrations.llm import LLMProviderError
from app.repositories.tasks import TaskRepository
from app.schemas import (
    AgentName,
    AnalysisResult,
    DevelopmentResult,
    ReviewIssue,
    ReviewResult,
    ReviewStatus,
    TaskStatus,
)
from app.services.orchestrator import TaskOrchestrator


class FakeRepositoryClient:
    def __init__(self, error=None):
        self.error = error

    def fetch(self, repository_url):
        if self.error:
            raise self.error
        return RepositorySnapshot(
            default_branch="main",
            tree=("README.md",),
            files=(RepositoryFile(path="README.md", content="Example"),),
        )


class FakeAnalyst:
    def analyze(self, prompt, repository):
        return AnalysisResult(
            task_summary=prompt,
            repository_summary=f"Branch: {repository.default_branch}",
        )


class FakeDeveloper:
    def __init__(self):
        self.previous_reviews = []
        self.previous_developments = []

    def develop(
        self,
        prompt,
        analysis,
        repository,
        previous_review,
        previous_development=None,
        *,
        workspace,
    ):
        self.previous_reviews.append(previous_review)
        self.previous_developments.append(previous_development)
        return DevelopmentResult(summary="Implementation", changed_files=["app.py"], diff="diff")


class FakeReviewer:
    def __init__(self, statuses):
        self.statuses = iter(statuses)
        self.previous_reviews = []

    def review(self, prompt, analysis, development, previous_review):
        self.previous_reviews.append(previous_review)
        status = next(self.statuses)
        return ReviewResult(
            status=status,
            summary=f"Review: {status.value}",
            issues=(
                [
                    ReviewIssue(
                        file="app.py",
                        description="Please revise.",
                        severity="minor",
                    )
                ]
                if status == ReviewStatus.CHANGES_REQUESTED
                else []
            ),
        )

    def review_repository(self, prompt, repository, analysis):
        assert repository.files
        return ReviewResult(status=next(self.statuses), summary="Reviewed existing files.")


def test_only_selected_agents_run(tmp_path):
    from itertools import combinations

    for size in (1, 2, 3):
        for team in combinations(AgentName, size):
            tasks, _, orchestrator, _, _ = create_orchestrator(tmp_path, [ReviewStatus.APPROVED])
            task = tasks.create("https://github.com/example/project", "Review code", list(team))
            orchestrator.run(task.task_id)
            result = tasks.get_result(task.task_id)
            assert result.status == TaskStatus.COMPLETED
            assert [run.agent for run in result.agent_runs] == list(team)


def test_standalone_reviewer_receives_repository_files_and_stops_after_findings(tmp_path):
    import json

    from app.agents import ReviewerAgent

    class ReviewClient:
        def complete(self, messages):
            payload = json.loads(messages[-1]["content"])
            assert payload["task"] == "Review docs"
            assert payload["files"] == {"README.md": "Example"}
            assert payload["analysis"] is None
            return '{"status":"changes_requested","summary":"Document installation."}'

    tasks, _, orchestrator, _, _ = create_orchestrator(tmp_path, [])
    orchestrator.reviewer = ReviewerAgent(ReviewClient())
    task = tasks.create("https://github.com/example/project", "Review docs", [AgentName.REVIEWER])
    orchestrator.run(task.task_id)
    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.COMPLETED_WITH_WARNINGS
    assert result.analysis is None and result.development is None
    assert [run.agent for run in result.agent_runs] == [AgentName.REVIEWER]


def create_orchestrator(tmp_path, statuses, repository_error=None):
    database = Database(tmp_path / "tasks.sqlite3")
    database.initialize()
    tasks = TaskRepository(database)
    task = tasks.create("https://github.com/example/project", "Add a feature")
    developer = FakeDeveloper()
    reviewer = FakeReviewer(statuses)
    orchestrator = TaskOrchestrator(
        tasks=tasks,
        repositories=FakeRepositoryClient(repository_error),
        analyst=FakeAnalyst(),
        developer=developer,
        reviewer=reviewer,
    )
    return tasks, task, orchestrator, developer, reviewer


def test_orchestrator_persists_results_and_completes_after_approval(tmp_path):
    tasks, task, orchestrator, developer, reviewer = create_orchestrator(
        tmp_path,
        [ReviewStatus.APPROVED],
    )

    orchestrator.run(task.task_id)

    saved_task = tasks.get(task.task_id)
    result = tasks.get_result(task.task_id)
    assert saved_task.status == TaskStatus.COMPLETED
    assert result.analysis.task_summary == "Add a feature"
    assert result.development.changed_files == ["app.py"]
    assert result.review.status == ReviewStatus.APPROVED
    assert [run.agent for run in result.agent_runs] == [
        AgentName.ANALYST,
        AgentName.DEVELOPER,
        AgentName.REVIEWER,
    ]
    assert developer.previous_reviews == [None]
    assert developer.previous_developments == [None]
    assert reviewer.previous_reviews == [None]


def test_orchestrator_limits_revision_cycles_to_two(tmp_path):
    tasks, task, orchestrator, developer, reviewer = create_orchestrator(
        tmp_path,
        [ReviewStatus.CHANGES_REQUESTED] * 3,
    )

    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.COMPLETED_WITH_WARNINGS
    assert len(developer.previous_reviews) == 3
    assert developer.previous_developments == [
        None,
        result.agent_runs[1].result,
        result.agent_runs[3].result,
    ]
    assert [run.iteration for run in result.agent_runs if run.agent == AgentName.DEVELOPER] == [0, 1, 2]
    assert [run.iteration for run in result.agent_runs if run.agent == AgentName.REVIEWER] == [0, 1, 2]
    assert reviewer.previous_reviews == [None, result.agent_runs[2].result, result.agent_runs[4].result]


def test_orchestrator_completes_with_warnings_when_reviewer_rejects(tmp_path):
    tasks, task, orchestrator, developer, _ = create_orchestrator(
        tmp_path,
        [ReviewStatus.REJECTED],
    )

    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.COMPLETED_WITH_WARNINGS
    assert len(developer.previous_reviews) == 1
    assert [run.agent for run in result.agent_runs] == [
        AgentName.ANALYST,
        AgentName.DEVELOPER,
        AgentName.REVIEWER,
    ]


def test_orchestrator_records_repository_timeout_as_failed_task(tmp_path):
    tasks, task, orchestrator, _, _ = create_orchestrator(
        tmp_path,
        [],
        TimeoutError("network timeout"),
    )

    orchestrator.run(task.task_id)

    saved_task = tasks.get(task.task_id)
    result = tasks.get_result(task.task_id)
    assert saved_task.status == TaskStatus.FAILED
    assert result.error.code == "task_timeout"
    assert result.agent_runs == []


def test_orchestrator_records_agent_timeout_as_failed_task(tmp_path):
    tasks, task, orchestrator, _, _ = create_orchestrator(
        tmp_path,
        [],
    )

    def timeout(prompt, repository):
        raise TimeoutError("agent timeout")

    orchestrator.analyst.analyze = timeout

    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.FAILED
    assert result.error.code == "task_timeout"
    assert result.error.details == {"stage": "analyst"}


def test_orchestrator_reports_provider_failures_by_stage(tmp_path):
    tasks, task, orchestrator, _, _ = create_orchestrator(
        tmp_path,
        [],
    )

    def provider_failure(prompt, repository):
        raise LLMProviderError("Provider unavailable.")

    orchestrator.analyst.analyze = provider_failure
    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.FAILED
    assert result.error.code == "agent_provider_failed"
    assert result.error.details == {"stage": "analyst"}


def test_real_agents_complete_and_revise_a_task_with_injected_llm(tmp_path):
    import json

    from app.agents import AnalystAgent, DeveloperAgent, ReviewerAgent

    responses = iter(
        [
            json.dumps(
                {
                    "task_summary": "Add a greeting",
                    "repository_summary": "A small Python project.",
                    "relevant_files": [{"path": "README.md", "reason": "Project overview."}],
                    "implementation_plan": ["Update the greeting function."],
                    "acceptance_criteria": ["The function returns a greeting."],
                    "risks": [],
                }
            ),
            json.dumps(
                {
                    "summary": "Added greeting.",
                    "changes": [{"path": "app.py", "content": "def greet():\n    return 'hi'\n"}],
                    "notes": [],
                }
            ),
            json.dumps(
                {
                    "status": "changes_requested",
                    "summary": "Add a test for the greeting.",
                    "issues": [
                        {
                            "file": "app.py",
                            "description": "No test covers the new function.",
                            "severity": "minor",
                        }
                    ],
                    "required_changes": ["Add a focused test."],
                }
            ),
            json.dumps(
                {
                    "summary": "Added greeting and its test.",
                    "changes": [
                        {
                            "path": "app.py",
                            "content": "def greet():\n    return 'hi'\n",
                        },
                        {"path": "test_app.py", "content": "from app import greet\n"},
                    ],
                    "notes": [],
                }
            ),
            json.dumps(
                {
                    "status": "approved",
                    "summary": "The task requirements are addressed.",
                    "issues": [],
                    "required_changes": [],
                }
            ),
        ]
    )
    prompts = []

    class FakeLLM:
        def complete(self, messages):
            prompts.append(messages)
            return next(responses)

    database = Database(tmp_path / "real-agents.sqlite3")
    database.initialize()
    tasks = TaskRepository(database)
    task = tasks.create("https://github.com/example/project", "Add a greeting")
    developer = DeveloperAgent(FakeLLM())
    shared_llm = FakeLLM()
    orchestrator = TaskOrchestrator(
        tasks=tasks,
        repositories=FakeRepositoryClient(),
        analyst=AnalystAgent(shared_llm),
        developer=developer,
        reviewer=ReviewerAgent(shared_llm),
    )
    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.COMPLETED
    assert result.analysis.relevant_files[0].content == "Example"
    assert result.development.changed_files == ["app.py", "test_app.py"]
    assert result.review.status == ReviewStatus.APPROVED
    assert [run.agent for run in result.agent_runs] == [
        AgentName.ANALYST,
        AgentName.DEVELOPER,
        AgentName.REVIEWER,
        AgentName.DEVELOPER,
        AgentName.REVIEWER,
    ]
    revision_payload = json.loads(prompts[3][1]["content"])
    assert revision_payload["review_feedback"]["required_changes"] == ["Add a focused test."]
    assert revision_payload["previous_development"]["changed_files"] == ["app.py"]


def test_orchestrator_rejects_malformed_agent_results(tmp_path):
    tasks, task, orchestrator, _, _ = create_orchestrator(
        tmp_path,
        [ReviewStatus.APPROVED],
    )
    orchestrator.analyst.analyze = lambda prompt, repository: {"invalid": "response"}

    orchestrator.run(task.task_id)

    result = tasks.get_result(task.task_id)
    assert result.status == TaskStatus.FAILED
    assert result.error.code == "invalid_agent_response"
    assert result.analysis is None
    assert result.agent_runs == []
