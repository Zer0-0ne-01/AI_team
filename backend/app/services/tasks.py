from app.repositories.tasks import TaskRepository
from app.schemas import TaskCreateRequest, TaskResponse, TaskResultResponse, TaskStatus
from app.services.errors import AppError


class TaskService:
    def __init__(self, repository: TaskRepository) -> None:
        self.repository = repository

    def create(self, payload: TaskCreateRequest) -> TaskResponse:
        return self.repository.create(payload.repository_url, payload.prompt, payload.agents)

    def get(self, task_id: str) -> TaskResponse:
        task = self.repository.get(task_id)
        if task is None:
            raise AppError(404, "task_not_found", "Task was not found")
        return task

    def get_result(self, task_id: str) -> TaskResultResponse:
        result = self.repository.get_result(task_id)
        if result is None:
            raise AppError(404, "task_not_found", "Task was not found")
        if result.status not in {
            TaskStatus.COMPLETED,
            TaskStatus.COMPLETED_WITH_WARNINGS,
            TaskStatus.FAILED,
        }:
            raise AppError(409, "result_not_ready", "Task result is not ready yet")
        return result
