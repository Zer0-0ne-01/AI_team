from fastapi import APIRouter, Request, status

from app.schemas import TaskCreateRequest, TaskResponse, TaskResultResponse
from app.services.tasks import TaskService

router = APIRouter()


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
def create_task(payload: TaskCreateRequest, request: Request) -> TaskResponse:
    return TaskService(request.app.state.tasks).create(payload)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: str, request: Request) -> TaskResponse:
    return TaskService(request.app.state.tasks).get(task_id)


@router.get("/tasks/{task_id}/result", response_model=TaskResultResponse)
def get_task_result(task_id: str, request: Request) -> TaskResultResponse:
    return TaskService(request.app.state.tasks).get_result(task_id)
