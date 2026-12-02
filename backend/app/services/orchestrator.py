import logging
import socket
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.agents import Analyst, Developer, Reviewer
from app.integrations.github import GitHubRepositoryClient, RepositoryFetchError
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
    ) -> None:
        self.tasks = tasks
        self.repositories = repositories
        self.analyst = analyst
        self.developer = developer
        self.reviewer = reviewer

    def run(self, task_id: str) -> None:
        stage = "loading_task"
        try:
            task = self.tasks.get(task_id)
            if task is None:
                logger.error("Cannot orchestrate unknown task %s", task_id)
                return

            stage = "repository"
            self.tasks.transition(task_id, TaskStatus.FETCHING_REPOSITORY)
            repository = self.repositories.fetch(task.repository_url)

            stage = AgentName.ANALYST.value
            self.tasks.transition(task_id, TaskStatus.ANALYZING)
            analysis = self._validate_result(
                self.analyst.analyze(task.prompt, repository),
                AnalysisResult,
            )
            self.tasks.record_agent_run(task_id, AgentName.ANALYST, 0, analysis)

            stage = AgentName.DEVELOPER.value
            self.tasks.transition(task_id, TaskStatus.DEVELOPING)
            development = self._validate_result(
                self.developer.develop(task.prompt, analysis, repository, None),
                DevelopmentResult,
            )
            self.tasks.record_agent_run(task_id, AgentName.DEVELOPER, 0, development)

            previous_review: ReviewResult | None = None
            for review_iteration in range(MAX_REVISION_ITERATIONS + 1):
                stage = AgentName.REVIEWER.value
                self.tasks.transition(task_id, TaskStatus.REVIEWING)
                review = self._validate_result(
                    self.reviewer.review(task.prompt, analysis, development, previous_review),
                    ReviewResult,
                )
                self.tasks.record_agent_run(task_id, AgentName.REVIEWER, review_iteration, review)

                if review.status == ReviewStatus.APPROVED:
                    self.tasks.transition(task_id, TaskStatus.COMPLETED)
                    return
                if review.status == ReviewStatus.REJECTED or review_iteration == MAX_REVISION_ITERATIONS:
                    self.tasks.transition(task_id, TaskStatus.COMPLETED_WITH_WARNINGS)
                    return

                self.tasks.transition(task_id, TaskStatus.REVISION)
                stage = AgentName.DEVELOPER.value
                self.tasks.transition(task_id, TaskStatus.DEVELOPING)
                development = self._validate_result(
                    self.developer.develop(task.prompt, analysis, repository, review),
                    DevelopmentResult,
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
        except ValidationError:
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
