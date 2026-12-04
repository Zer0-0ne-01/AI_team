import logging
from functools import partial
from contextlib import asynccontextmanager

from ai_team.config import Settings as InfrastructureSettings
from ai_team.infra.search import search
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import router
from app.agents import AnalystAgent, DeveloperAgent, ReviewerAgent
from app.config import Settings
from app.database import Database
from app.integrations.github import GitHubRepositoryClient
from app.integrations.llm import LLMClient
from app.repositories.tasks import TaskRepository
from app.schemas import AgentError, ApiError
from app.services.errors import AppError
from app.services.orchestrator import TaskOrchestrator

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.database_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.initialize()
        yield

    application = FastAPI(title="Agent Team API", version="0.1.0", lifespan=lifespan)
    application.state.database = database
    application.state.tasks = TaskRepository(database)
    llm = LLMClient(settings)
    search_settings = InfrastructureSettings(
        search_provider=settings.search_provider,
        tavily_api_key=settings.tavily_api_key,
    )
    application.state.orchestrator = TaskOrchestrator(
        tasks=application.state.tasks,
        repositories=GitHubRepositoryClient(token=settings.github_token),
        analyst=AnalystAgent(llm, searcher=partial(search, settings=search_settings)),
        developer=DeveloperAgent(llm),
        reviewer=ReviewerAgent(llm),
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    application.include_router(router)

    @application.exception_handler(AppError)
    async def handle_app_error(_: Request, error: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content=ApiError(error=error.error).model_dump(mode="json"),
        )

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        validation_errors = [
            {"location": item["loc"], "message": item["msg"], "type": item["type"]}
            for item in error.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=ApiError(
                error=AgentError(
                    code="validation_error",
                    message="Request validation failed",
                    details={"errors": validation_errors},
                )
            ).model_dump(mode="json"),
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, error: Exception) -> JSONResponse:
        logger.exception("Unhandled backend error", exc_info=error)
        return JSONResponse(
            status_code=500,
            content=ApiError(
                error=AgentError(code="internal_error", message="An internal server error occurred")
            ).model_dump(mode="json"),
        )

    return application


app = create_app()
