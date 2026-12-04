from datetime import datetime
from enum import Enum
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskStatus(str, Enum):
    CREATED = "created"
    FETCHING_REPOSITORY = "fetching_repository"
    ANALYZING = "analyzing"
    DEVELOPING = "developing"
    REVIEWING = "reviewing"
    REVISION = "revision"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"

    def can_transition_to(self, next_status: "TaskStatus") -> bool:
        return next_status in ALLOWED_TASK_TRANSITIONS[self]


ALLOWED_TASK_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.CREATED: frozenset({TaskStatus.FETCHING_REPOSITORY, TaskStatus.FAILED}),
    TaskStatus.FETCHING_REPOSITORY: frozenset({TaskStatus.ANALYZING, TaskStatus.DEVELOPING, TaskStatus.REVIEWING, TaskStatus.FAILED}),
    TaskStatus.ANALYZING: frozenset({TaskStatus.DEVELOPING, TaskStatus.REVIEWING, TaskStatus.COMPLETED, TaskStatus.FAILED}),
    TaskStatus.DEVELOPING: frozenset({TaskStatus.REVIEWING, TaskStatus.COMPLETED, TaskStatus.FAILED}),
    TaskStatus.REVIEWING: frozenset({
        TaskStatus.REVISION,
        TaskStatus.COMPLETED,
        TaskStatus.COMPLETED_WITH_WARNINGS,
        TaskStatus.FAILED,
    }),
    TaskStatus.REVISION: frozenset({TaskStatus.DEVELOPING, TaskStatus.FAILED}),
    TaskStatus.COMPLETED: frozenset(),
    TaskStatus.COMPLETED_WITH_WARNINGS: frozenset(),
    TaskStatus.FAILED: frozenset(),
}


class ReviewStatus(str, Enum):
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"


class IssueSeverity(str, Enum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class RelevantFile(StrictModel):
    path: str
    reason: str
    content: str | None = None


class TechnicalSource(StrictModel):
    title: str
    url: str
    snippet: str = ""


class AnalysisResult(StrictModel):
    task_summary: str
    repository_summary: str
    relevant_files: list[RelevantFile] = Field(default_factory=list)
    implementation_plan: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    technical_sources: list[TechnicalSource] = Field(default_factory=list)


class DevelopmentResult(StrictModel):
    summary: str
    changed_files: list[str] = Field(default_factory=list)
    diff: str
    notes: list[str] = Field(default_factory=list)


class ReviewIssue(StrictModel):
    file: str
    description: str
    severity: IssueSeverity


class ReviewResult(StrictModel):
    status: ReviewStatus
    summary: str
    issues: list[ReviewIssue] = Field(default_factory=list)
    required_changes: list[str] = Field(default_factory=list)


class AgentName(str, Enum):
    ANALYST = "analyst"
    DEVELOPER = "developer"
    REVIEWER = "reviewer"


class AgentRun(StrictModel):
    agent: AgentName
    iteration: int
    result: AnalysisResult | DevelopmentResult | ReviewResult
    created_at: datetime


class AgentError(StrictModel):
    code: str
    message: str
    details: dict[str, object] | None = None


class ApiError(StrictModel):
    error: AgentError


class TaskCreateRequest(StrictModel):
    repository_url: str = Field(min_length=1, max_length=2048)
    prompt: str = Field(min_length=1, max_length=10000)
    agents: list[AgentName] = Field(default_factory=lambda: list(AgentName), min_length=1, max_length=3)

    @field_validator("agents")
    @classmethod
    def validate_agents(cls, value: list[AgentName]) -> list[AgentName]:
        if len(set(value)) != len(value):
            raise ValueError("Selected agents must be unique")
        return [agent for agent in AgentName if agent in value]

    @field_validator("repository_url")
    @classmethod
    def validate_repository_url(cls, value: str) -> str:
        value = value.strip()
        try:
            parsed = urlsplit(value)
            path_parts = [part for part in parsed.path.strip("/").split("/") if part]
            if (
                parsed.scheme != "https"
                or parsed.hostname != "github.com"
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port is not None
                or parsed.query
                or parsed.fragment
                or len(path_parts) != 2
            ):
                raise ValueError
        except ValueError as error:
            raise ValueError("repository_url must be an HTTPS URL to a public GitHub repository") from error

        owner, repository = path_parts
        if repository.endswith(".git"):
            repository = repository[:-4]
        if not owner or not repository or not all(
            character.isalnum() or character in "._-" for character in owner + repository
        ):
            raise ValueError("repository_url must identify a GitHub owner and repository")
        return f"https://github.com/{owner}/{repository}"

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("prompt must not be blank")
        return value


class TaskResponse(StrictModel):
    task_id: str
    agents: list[AgentName] = Field(default_factory=lambda: list(AgentName))
    repository_url: str
    prompt: str
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
    error: AgentError | None = None


class TaskResultResponse(StrictModel):
    task_id: str
    agents: list[AgentName] = Field(default_factory=lambda: list(AgentName))
    status: TaskStatus
    analysis: AnalysisResult | None = None
    development: DevelopmentResult | None = None
    review: ReviewResult | None = None
    agent_runs: list[AgentRun] = Field(default_factory=list)
    error: AgentError | None = None


class HealthResponse(StrictModel):
    status: str
    database: str
