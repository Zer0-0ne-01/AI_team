import json
import sqlite3
from datetime import datetime, timezone
from typing import TypeVar
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from app.database import Database
from app.schemas import (
    AgentName,
    AgentRun,
    AgentError,
    AnalysisResult,
    DevelopmentResult,
    ReviewResult,
    TaskResponse,
    TaskResultResponse,
    TaskStatus,
)

ResultModel = TypeVar("ResultModel", bound=BaseModel)


class InvalidTaskTransitionError(RuntimeError):
    pass


class TaskRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, repository_url: str, prompt: str, agents: list[AgentName] | None = None) -> TaskResponse:
        if agents is None:
            agents = list(AgentName)
        task_id = str(uuid4())
        now = datetime.now(timezone.utc)
        with self.database.connect() as connection:
            connection.execute(
                """
                INSERT INTO tasks (id, repository_url, prompt, status, created_at, updated_at, agents)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (task_id, repository_url, prompt, TaskStatus.CREATED.value, now.isoformat(), now.isoformat(), json.dumps(agents)),
            )
        return TaskResponse(
            task_id=task_id,
            agents=agents,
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
            run_rows = connection.execute(
                """
                SELECT agent, iteration, result, created_at
                FROM task_agent_runs
                WHERE task_id = ?
                ORDER BY id
                """,
                (task_id,),
            ).fetchall()
        if row is None:
            return None
        task = self._task_from_row(row)
        if task.status not in {
            TaskStatus.COMPLETED,
            TaskStatus.COMPLETED_WITH_WARNINGS,
            TaskStatus.FAILED,
        }:
            return TaskResultResponse(task_id=task_id, status=task.status, agents=task.agents)
        return TaskResultResponse(
            task_id=task_id,
            agents=task.agents,
            status=task.status,
            analysis=self._parse_result(row["analysis_result"], AnalysisResult),
            development=self._parse_result(row["development_result"], DevelopmentResult),
            review=self._parse_result(row["review_result"], ReviewResult),
            agent_runs=[
                AgentRun(
                    agent=AgentName(run["agent"]),
                    iteration=run["iteration"],
                    result=self._parse_agent_run(run["agent"], run["result"]),
                    created_at=datetime.fromisoformat(run["created_at"]),
                )
                for run in run_rows
            ],
            error=AgentError.model_validate_json(row["error"]) if row["error"] else None,
        )

    def transition(self, task_id: str, next_status: TaskStatus, error: AgentError | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.database.connect() as connection:
            row = connection.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"Task {task_id} was not found")
            current_status = TaskStatus(row["status"])
            if not current_status.can_transition_to(next_status):
                raise InvalidTaskTransitionError(
                    f"Cannot transition task from {current_status.value} to {next_status.value}"
                )
            connection.execute(
                "UPDATE tasks SET status = ?, updated_at = ?, error = ? WHERE id = ?",
                (
                    next_status.value,
                    now,
                    error.model_dump_json() if error is not None else None,
                    task_id,
                ),
            )

    def record_agent_run(
        self,
        task_id: str,
        agent: AgentName,
        iteration: int,
        result: BaseModel,
    ) -> None:
        result_json = result.model_dump_json()
        created_at = datetime.now(timezone.utc).isoformat()
        result_column = {
            AgentName.ANALYST: "analysis_result",
            AgentName.DEVELOPER: "development_result",
            AgentName.REVIEWER: "review_result",
        }[agent]
        with self.database.connect() as connection:
            cursor = connection.execute(
                f"UPDATE tasks SET {result_column} = ?, updated_at = ? WHERE id = ?",
                (result_json, created_at, task_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Task {task_id} was not found")
            connection.execute(
                """
                INSERT INTO task_agent_runs (task_id, agent, iteration, result, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (task_id, agent.value, iteration, result_json, created_at),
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
    def _parse_agent_run(agent: str, value: str) -> BaseModel:
        model = {
            AgentName.ANALYST.value: AnalysisResult,
            AgentName.DEVELOPER.value: DevelopmentResult,
            AgentName.REVIEWER.value: ReviewResult,
        }[agent]
        try:
            return model.model_validate_json(value)
        except ValidationError as error:
            raise RuntimeError("Stored agent run is invalid") from error

    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> TaskResponse:
        return TaskResponse(
            task_id=row["id"],
            agents=json.loads(row["agents"]),
            repository_url=row["repository_url"],
            prompt=row["prompt"],
            status=TaskStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            error=AgentError.model_validate_json(row["error"]) if row["error"] else None,
        )
