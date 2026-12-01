import sqlite3

from fastapi import APIRouter, Request

from app.schemas import HealthResponse
from app.services.errors import AppError

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    try:
        request.app.state.database.check()
    except sqlite3.Error as error:
        raise AppError(503, "database_unavailable", "Database is unavailable") from error
    return HealthResponse(status="ok", database="ok")
