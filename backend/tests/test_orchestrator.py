from app.database import Database
from app.integrations.github import RepositoryFile, RepositorySnapshot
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

    def develop(self, prompt, analysis, repository, previous_review):
        self.previous_reviews.append(previous_review)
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
    assert [run.iteration for run in result.agent_runs if run.agent == AgentName.DEVELOPER] == [0, 1, 2]
    assert [run.iteration for run in result.agent_runs if run.agent == AgentName.REVIEWER] == [0, 1, 2]
    assert reviewer.previous_reviews == [None, result.agent_runs[2].result, result.agent_runs[4].result]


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
