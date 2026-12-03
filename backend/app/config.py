import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_path: Path
    cors_origins: tuple[str, ...]
    llm_provider: str = "openai"
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: float = 60.0

    @classmethod
    def from_env(cls) -> "Settings":
        default_database = Path(__file__).resolve().parents[1] / "data" / "agent_team.sqlite3"
        database_path = Path(os.getenv("DATABASE_PATH", str(default_database))).expanduser()
        cors_origins = tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if origin.strip()
        )
        return cls(
            database_path=database_path,
            cors_origins=cors_origins,
            llm_provider=os.getenv("LLM_PROVIDER", "openai").strip().lower(),
            llm_api_key=os.getenv("LLM_API_KEY") or None,
            llm_model=os.getenv("LLM_MODEL") or None,
            llm_base_url=os.getenv("LLM_BASE_URL") or None,
            llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
        )
