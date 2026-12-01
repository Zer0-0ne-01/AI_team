import sqlite3
from datetime import datetime, timezone
from typing import TypeVar
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from app.database import Database
from app.schemas import (
    AgentError,
    AnalysisResult,
    DevelopmentResult,
    ReviewResult,
    TaskResponse,
    TaskResultResponse,
    TaskStatus,
)

ResultModel = TypeVar("ResultModel", bound=BaseModel)


class TaskRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, repository_url: str, prompt: str) -> TaskResponse:
        task_id = str(uuid4())
        now = datetime.now(timezone.utc)
        with self.database.connect() as connection:
            connection.execute(
                """
                INSERT INTO tasks (id, repository_url, prompt, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (task_id, repository_url, prompt, TaskStatus.CREATED.value, now.isoformat(), now.isoformat()),
            )
        return TaskResponse(
            task_id=task_id,
            repository_url=repository_url,
            prompt=prompt,
            status=TaskStatus.CREATED,
            created_at=now,
            updated_at=now,
        )

    def get(self, task_id: str) -> TaskResponse | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        return self._task_from_row(row)

    def get_result(self, task_id: str) -> TaskResultResponse | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        task = self._task_from_row(row)
        if task.status not in {
            TaskStatus.COMPLETED,
            TaskStatus.COMPLETED_WITH_WARNINGS,
            TaskStatus.FAILED,
        }:
            return TaskResultResponse(task_id=task_id, status=task.status)
        return TaskResultResponse(
            task_id=task_id,
            status=task.status,
            analysis=self._parse_result(row["analysis_result"], AnalysisResult),
            development=self._parse_result(row["development_result"], DevelopmentResult),
            review=self._parse_result(row["review_result"], ReviewResult),
            error=AgentError.model_validate_json(row["error"]) if row["error"] else None,
        )

    @staticmethod
    def _parse_result(value: str | None, model: type[ResultModel]) -> ResultModel | None:
        if value is None:
            return None
        try:
            return model.model_validate_json(value)
        except ValidationError as error:
            raise RuntimeError("Stored task result is invalid") from error

    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> TaskResponse:
        return TaskResponse(
            task_id=row["id"],
            repository_url=row["repository_url"],
            prompt=row["prompt"],
            status=TaskStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            error=AgentError.model_validate_json(row["error"]) if row["error"] else None,
        )
