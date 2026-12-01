import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_path: Path
    cors_origins: tuple[str, ...]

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
        return cls(database_path=database_path, cors_origins=cors_origins)
