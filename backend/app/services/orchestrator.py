import logging
import socket
import tempfile
from pathlib import Path
from typing import TypeVar

from ai_team.agents.contracts import RepoSnapshot
from ai_team.infra.workspace import Workspace
from pydantic import BaseModel, ValidationError

from app.agents import AgentResponseError, Analyst, Developer, Reviewer
from app.integrations.github import GitHubRepositoryClient, RepositoryFetchError
from app.integrations.llm import LLMProviderError
from app.repositories.tasks import TaskRepository
from app.schemas import (
    AgentError,
    AgentName,
    AnalysisResult,
    DevelopmentResult,
    ReviewResult,
    ReviewStatus,
    TaskStatus,
)

logger = logging.getLogger(__name__)
MAX_REVISION_ITERATIONS = 2
ResultModel = TypeVar("ResultModel", bound=BaseModel)


class TaskOrchestrator:
    def __init__(
        self,
        tasks: TaskRepository,
        repositories: GitHubRepositoryClient,
        analyst: Analyst,
        developer: Developer,
        reviewer: Reviewer,
        workspace_base_dir: str | Path | None = None,
    ) -> None:
        self.tasks = tasks
        self.repositories = repositories
        self.analyst = analyst
        self.developer = developer
        self.reviewer = reviewer
        self.workspace_base_dir = Path(
            workspace_base_dir or Path(tempfile.gettempdir()) / "ai-team-workspaces"
        )

    def run(self, task_id: str) -> None:
        stage = "loading_task"
        workspace: Workspace | None = None
        try:
            task = self.tasks.get(task_id)
            if task is None:
                logger.error("Cannot orchestrate unknown task %s", task_id)
                return

            logger.info("Starting task %s", task_id)
            stage = "repository"
            logger.info("Fetching repository for task %s", task_id)
            self.tasks.transition(task_id, TaskStatus.FETCHING_REPOSITORY)
            repository = self.repositories.fetch(task.repository_url)
            logger.info(
                "Fetched repository for task %s: %d files selected from %d tree entries",
                task_id,
                len(repository.files),
                len(repository.tree),
            )
            workspace = Workspace(task_id, str(self.workspace_base_dir))
            workspace.init_from_snapshot(
                RepoSnapshot(files={file.path: file.content for file in repository.files})
            )

            analysis = None
            if AgentName.ANALYST in task.agents:
                stage = AgentName.ANALYST.value
                self.tasks.transition(task_id, TaskStatus.ANALYZING)
                analysis = self._validate_result(self.analyst.analyze(task.prompt, repository), AnalysisResult)
                self.tasks.record_agent_run(task_id, AgentName.ANALYST, 0, analysis)

            development = None
            if AgentName.DEVELOPER in task.agents:
                stage = AgentName.DEVELOPER.value
                self.tasks.transition(task_id, TaskStatus.DEVELOPING)
                development = self._validate_result(
                    self.developer.develop(
                        task.prompt,
                        analysis,
                        repository,
                        None,
                        None,
                        workspace=workspace,
                    ),
                    DevelopmentResult,
                )
                self.tasks.record_agent_run(task_id, AgentName.DEVELOPER, 0, development)

            if AgentName.REVIEWER not in task.agents:
                self.tasks.transition(task_id, TaskStatus.COMPLETED)
                return

            previous_review: ReviewResult | None = None
            for review_iteration in range(MAX_REVISION_ITERATIONS + 1):
                stage = AgentName.REVIEWER.value
                logger.info(
                    "Running %s for task %s (iteration %d)",
                    stage,
                    task_id,
                    review_iteration,
                )
                self.tasks.transition(task_id, TaskStatus.REVIEWING)
                if development is None:
                    response = self.reviewer.review_repository(task.prompt, repository, analysis)
                else:
                    response = self.reviewer.review(task.prompt, analysis, development, previous_review)
                review = self._validate_result(response, ReviewResult)
                self.tasks.record_agent_run(task_id, AgentName.REVIEWER, review_iteration, review)

                if review.status == ReviewStatus.APPROVED:
                    self.tasks.transition(task_id, TaskStatus.COMPLETED)
                    logger.info("Task %s completed after approved review", task_id)
                    return
                if development is None or review.status == ReviewStatus.REJECTED or review_iteration == MAX_REVISION_ITERATIONS:
                    self.tasks.transition(task_id, TaskStatus.COMPLETED_WITH_WARNINGS)
                    logger.warning(
                        "Task %s completed with warnings after review status %s at iteration %d",
                        task_id,
                        review.status.value,
                        review_iteration,
                    )
                    return

                logger.info(
                    "Reviewer requested changes for task %s; starting revision %d",
                    task_id,
                    review_iteration + 1,
                )
                self.tasks.transition(task_id, TaskStatus.REVISION)
                stage = AgentName.DEVELOPER.value
                logger.info("Running %s revision for task %s", stage, task_id)
                self.tasks.transition(task_id, TaskStatus.DEVELOPING)
                development = self._validate_result(
                    self.developer.develop(
                        task.prompt,
                        analysis,
                        repository,
                        review,
                        development,
                        workspace=workspace,
                    ),
                    DevelopmentResult,
                )
                logger.info(
                    "Completed %s revision for task %s: %d changed files",
                    stage,
                    task_id,
                    len(development.changed_files),
                )
                self.tasks.record_agent_run(
                    task_id,
                    AgentName.DEVELOPER,
                    review_iteration + 1,
                    development,
                )
                previous_review = review
        except RepositoryFetchError as error:
            logger.warning("Repository fetch failed for task %s: %s", task_id, error)
            self._fail(task_id, AgentError(code=error.code, message=str(error), details={"stage": stage}))
        except (TimeoutError, socket.timeout):
            logger.exception("Task %s timed out during %s", task_id, stage)
            self._fail(
                task_id,
                AgentError(
                    code="task_timeout",
                    message="Task processing timed out.",
                    details={"stage": stage},
                ),
            )
        except LLMProviderError:
            logger.exception("AI provider request failed for task %s during %s", task_id, stage)
            self._fail(
                task_id,
                AgentError(
                    code="agent_provider_failed",
                    message="An AI provider request failed.",
                    details={"stage": stage},
                ),
            )
        except (ValidationError, AgentResponseError):
            logger.exception("Agent returned an invalid response for task %s during %s", task_id, stage)
            self._fail(
                task_id,
                AgentError(
                    code="invalid_agent_response",
                    message="An agent returned a response that does not match its contract.",
                    details={"stage": stage},
                ),
            )
        except Exception:
            logger.exception("Task %s failed during %s", task_id, stage)
            self._fail(
                task_id,
                AgentError(
                    code="orchestration_failed",
                    message="Task processing failed.",
                    details={"stage": stage},
                ),
            )
        finally:
            if workspace is not None:
                try:
                    workspace.cleanup()
                except OSError:
                    logger.exception("Could not clean workspace for task %s", task_id)

    def _fail(self, task_id: str, error: AgentError) -> None:
        try:
            self.tasks.transition(task_id, TaskStatus.FAILED, error)
        except Exception:
            logger.exception("Could not save failure state for task %s", task_id)

    @staticmethod
    def _validate_result(
        result: object,
        model: type[ResultModel],
    ) -> ResultModel:
        return model.model_validate(result)
